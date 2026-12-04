import asyncio
import base64
import contextlib
import hmac
import ipaddress
import json
import logging
from typing import Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ValidationError

from . import admin as admin_read
from .alerts import Alerter, discord_sender, mask_ip
from .config import Settings, load_settings
from .ratelimit import RateLimiter
from .retention import purge_expired
from .objectstore import ObjectStore, OciObjectStore
from .schemas import DiagnosticBundle, LabelBatch, LogBatch, ShareComplete, ShareCreate
from .shares import ShareError, ShareService
from .stats import DailyStats
from .storage import FileStore, list_labels

log = logging.getLogger("receiver")


def _rejected_field_names(error: ValidationError) -> list[str]:
    names = []
    for item in error.errors(include_url=False, include_context=False, include_input=False):
        name = next((p for p in reversed(item["loc"]) if isinstance(p, str)), "body")
        names.append(name)
    return names


def _encode_cursor(key: tuple[str, str, str] | None) -> str | None:
    return base64.urlsafe_b64encode(json.dumps(key).encode()).decode() if key else None


def _decode_cursor(text: str) -> tuple[str, str, str] | None:
    try:
        key = json.loads(base64.urlsafe_b64decode(text.encode()))
        return tuple(key) if isinstance(key, list) and len(key) == 3 else None
    except ValueError:
        return None


REJECTED_STATUSES = {401, 404, 405, 413, 422}
REASONS = {"requests": "요청이 너무 많음", "failures": "거부되는 요청이 반복됨"}


def client_ip(request: Request) -> str:
    """receiver 는 caddy 뒤에서만 접근되므로 caddy 가 붙인 X-Forwarded-For 의 마지막 값이 실제 클라이언트다."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    try:
        return str(ipaddress.ip_address(forwarded))
    except ValueError:
        return request.client.host if request.client else "unknown"


def create_app(
    settings: Settings | None = None, alerter: Alerter | None = None, object_store: ObjectStore | None = None
) -> FastAPI:
    settings = settings or load_settings()
    store = FileStore(settings.data_dir)
    stats = DailyStats(settings.data_dir)
    if alerter is None:
        url = settings.discord_webhook_url
        alerter = Alerter(discord_sender(url) if url else None)

    def on_block(ip: str, reason: str) -> None:
        alerter.notify(
            f"[lumia receiver] 차단: {mask_ip(ip)} — {REASONS.get(reason, reason)} "
            f"({settings.rate_limit_window_sec // 60}분 기준, {settings.block_sec // 60}분간 차단)"
        )

    share_state: dict = {"service": None}

    def shares() -> ShareService:
        if not settings.share_enabled:
            raise HTTPException(status_code=404, detail="not found")
        if share_state["service"] is None:
            try:
                store = object_store or OciObjectStore(
                    namespace=settings.share_namespace, bucket=settings.share_bucket, region=settings.share_region
                )
            except Exception:
                log.exception("object storage client failed")
                raise HTTPException(status_code=503, detail="share storage unavailable")
            share_state["service"] = ShareService(settings.data_dir, settings, store)
        return share_state["service"]

    def share_error(e: ShareError) -> JSONResponse:
        return JSONResponse({"detail": {"code": e.code, "message": e.message}}, status_code=e.status)

    limiter = RateLimiter(
        window_sec=settings.rate_limit_window_sec,
        max_requests=settings.rate_limit_requests,
        max_failures=settings.rate_limit_failures,
        block_sec=settings.block_sec,
        on_block=on_block,
    )

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        async def purge_forever():
            while True:
                try:
                    removed = await asyncio.to_thread(purge_expired, settings.data_dir, settings.retention_days)
                    if removed:
                        log.info("purged %d expired files", removed)
                    if settings.share_enabled:
                        swept = await asyncio.to_thread(shares().sweep)
                        if swept:
                            log.info("swept %d shares", swept)
                except Exception:
                    log.exception("retention purge failed")
                await asyncio.sleep(settings.purge_interval_sec)

        task = asyncio.create_task(purge_forever())
        try:
            yield
        finally:
            task.cancel()

    app = FastAPI(title="receiver", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.share_store = object_store

    @app.middleware("http")
    async def limit_body(request: Request, call_next):
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > settings.max_body_bytes:
            return JSONResponse({"detail": "payload too large"}, status_code=413)
        return await call_next(request)

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if not request.url.path.startswith("/v1/"):
            return await call_next(request)
        if request.url.path.startswith("/v1/admin/") and settings.admin_token:
            if hmac.compare_digest(request.headers.get("x-admin-token", ""), settings.admin_token):
                return await call_next(request)
        ip = client_ip(request)
        if not limiter.allow(ip):
            return JSONResponse(
                {"detail": "too many requests"}, status_code=429, headers={"Retry-After": str(settings.block_sec)}
            )
        response = await call_next(request)
        if response.status_code in REJECTED_STATUSES:
            limiter.record_failure(ip)
        return response

    def require_token(x_api_token: str = Header(default="")) -> None:
        if not any(hmac.compare_digest(x_api_token, token) for token in settings.api_tokens):
            raise HTTPException(status_code=401, detail="invalid token")

    def require_admin(x_admin_token: str = Header(default="")) -> None:
        if not settings.admin_token:
            raise HTTPException(status_code=404, detail="not found")
        if not hmac.compare_digest(x_admin_token, settings.admin_token):
            raise HTTPException(status_code=401, detail="invalid token")

    async def parse(request: Request, endpoint: str, model: type[BaseModel]):
        raw = await request.body()
        if len(raw) > settings.max_body_bytes:
            raise HTTPException(status_code=413, detail="payload too large")
        context: dict = {}
        try:
            batch = model.model_validate(json.loads(raw), context=context)
        except (ValueError, ValidationError) as e:
            names = _rejected_field_names(e) if isinstance(e, ValidationError) else ["body"]
            await run_in_threadpool(stats.record, endpoint, len(raw), rejected_fields=names)
            detail = (
                e.errors(include_url=False, include_context=False, include_input=False)
                if isinstance(e, ValidationError)
                else "invalid json"
            )
            return None, JSONResponse({"detail": detail}, status_code=422)
        await run_in_threadpool(stats.record, endpoint, len(raw), dropped=context.get("dropped", ()))
        return batch, None

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/v1/labels", dependencies=[Depends(require_token)])
    async def post_labels(request: Request):
        batch, error = await parse(request, "labels", LabelBatch)
        if error:
            return error
        saved = await run_in_threadpool(
            store.save_labels, batch.mode, batch.installId, batch.appVersion, batch.schemaVersion,
            [item.model_dump(exclude_none=True) for item in batch.labels],
        )
        return {"saved": saved}

    @app.post("/v1/logs", dependencies=[Depends(require_token)])
    async def post_logs(request: Request):
        batch, error = await parse(request, "logs", LogBatch)
        if error:
            return error
        await run_in_threadpool(
            store.append_log, batch.mode, batch.installId,
            {"schemaVersion": batch.schemaVersion, "env": batch.env.model_dump(exclude_none=True),
             "entries": [e.model_dump(exclude_none=True) for e in batch.entries]},
        )
        return {"saved": len(batch.entries)}

    @app.post("/v1/diagnostics", dependencies=[Depends(require_token)])
    async def post_diagnostics(request: Request):
        batch, error = await parse(request, "diagnostics", DiagnosticBundle)
        if error:
            return error
        receipt = await run_in_threadpool(
            store.save_diagnostic, batch.mode, batch.installId,
            {"schemaVersion": batch.schemaVersion, "displayId": batch.displayId,
             "env": batch.env.model_dump(exclude_none=True),
             "entries": [e.model_dump(exclude_none=True) for e in batch.entries]},
        )
        return {"receiptId": receipt, "saved": len(batch.entries)}

    @app.get("/v1/admin/labels", dependencies=[Depends(require_admin)])
    def export_labels(mode: Literal["dev", "release"] = "release", after: str = "", limit: int = Query(500, ge=1, le=2000)):
        labels, last, more = list_labels(settings.data_dir, mode, _decode_cursor(after), limit)
        cursor = _encode_cursor(last)
        return {"labels": labels, "next": cursor if more else None, "cursor": cursor}

    @app.get("/v1/admin/status", dependencies=[Depends(require_admin)])
    def admin_status():
        return admin_read.server_status(
            settings.data_dir, blocked_ips=limiter.blocked_count(), retention_days=settings.retention_days
        )

    @app.get("/v1/admin/diagnostics", dependencies=[Depends(require_admin)])
    def admin_diagnostics(
        mode: Literal["dev", "release"] = "release",
        q: str = "",
        limit: int = Query(50, ge=1, le=500),
        offset: int = Query(0, ge=0),
    ):
        items, total = admin_read.list_diagnostics(settings.data_dir, mode, q, limit, offset)
        return {"total": total, "items": items}

    @app.get("/v1/admin/diagnostics/{receipt_id}", dependencies=[Depends(require_admin)])
    def admin_diagnostic(receipt_id: str, mode: Literal["dev", "release"] = "release"):
        record = admin_read.get_diagnostic(settings.data_dir, mode, receipt_id)
        if record is None:
            raise HTTPException(status_code=404, detail="not found")
        return record

    @app.get("/v1/admin/logs/groups", dependencies=[Depends(require_admin)])
    def admin_log_groups(mode: Literal["dev", "release"] = "release"):
        return {"groups": admin_read.group_log_entries(settings.data_dir, mode)}

    @app.get("/v1/admin/logs", dependencies=[Depends(require_admin)])
    def admin_logs(
        mode: Literal["dev", "release"] = "release",
        installId: str = "",
        level: str = "",
        q: str = "",
        limit: int = Query(100, ge=1, le=1000),
        offset: int = Query(0, ge=0),
    ):
        items, total = admin_read.list_log_entries(
            settings.data_dir, mode, install_id=installId, level=level, q=q, limit=limit, offset=offset
        )
        return {"total": total, "items": items}

    @app.delete("/v1/installs/{install_id}", dependencies=[Depends(require_token)])
    def delete_install(install_id: UUID):
        deleted = store.delete_install(install_id)
        if settings.share_enabled:
            deleted = shares().delete_install(str(install_id)) or deleted
        return {"deleted": deleted}

    @app.get("/v1/share/config", dependencies=[Depends(require_token)])
    def share_config():
        if not settings.share_enabled:
            return {"enabled": False}
        return shares().config()

    @app.post("/v1/shares", dependencies=[Depends(require_token)])
    async def create_share(request: Request):
        service = shares()
        body, error = await parse(request, "shares", ShareCreate)
        if error:
            return error
        try:
            return await run_in_threadpool(
                service.create, install_id=str(body.installId), mode=body.mode, lifetime_days=body.lifetimeDays,
                size_bytes=body.sizeBytes, duration_sec=body.durationSec, width=body.width, height=body.height,
                thumbnail_bytes=body.thumbnailBytes,
            )
        except ShareError as e:
            return share_error(e)

    @app.post("/v1/shares/{share_id}/complete", dependencies=[Depends(require_token)])
    async def complete_share(share_id: str, request: Request):
        service = shares()
        body, error = await parse(request, "shares-complete", ShareComplete)
        if error:
            return error
        try:
            return await run_in_threadpool(service.complete, share_id, str(body.installId))
        except ShareError as e:
            return share_error(e)

    @app.get("/v1/installs/{install_id}/shares", dependencies=[Depends(require_token)])
    def list_shares(install_id: UUID):
        return {"shares": shares().list_for(str(install_id))}

    @app.delete("/v1/installs/{install_id}/shares/{share_id}", dependencies=[Depends(require_token)])
    def delete_share(install_id: UUID, share_id: str):
        return {"deleted": shares().delete(share_id, str(install_id))}

    @app.get("/v1/admin/shares", dependencies=[Depends(require_admin)])
    def admin_shares():
        return {"shares": shares().admin_list()}

    @app.delete("/v1/admin/shares/{share_id}", dependencies=[Depends(require_admin)])
    def admin_take_down(share_id: str):
        if not shares().take_down(share_id):
            raise HTTPException(status_code=404, detail="not found")
        return {"removed": True}

    @app.api_route("/c/{share_id}", methods=["GET", "HEAD"])
    def share_page(share_id: str, request: Request):
        if not settings.share_enabled:
            raise HTTPException(status_code=404, detail="not found")
        status, page = shares().page(share_id)
        headers = {
            "Cache-Control": "public, max-age=300" if status == 200 else "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; media-src https:; img-src https:; style-src 'unsafe-inline'",
        }
        if request.method == "HEAD":
            return Response(status_code=status, headers=headers, media_type="text/html; charset=utf-8")
        return HTMLResponse(page, status_code=status, headers=headers)

    return app
