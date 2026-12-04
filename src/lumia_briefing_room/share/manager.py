"""클립 공유: 다시 인코딩 → 서버 할당 → 오브젝트 스토리지에 직접 업로드 → 완료, 그리고 내가 공유한 링크 목록·삭제.

네트워크는 ① 빌드(번들 `share: true`)나 `LUMIA_SHARE_ENABLED` 로 공유가 켜져 있고 ② 사용자가 공유 가능한 클립을 열거나
공유·목록·삭제를 누를 때만 쓴다. 꺼져 있으면 `status()` 도 네트워크를 쓰지 않는다. 올리는 것은 다시 인코딩한 영상과
그 영상의 한 장면(썸네일)뿐이고, 서버에는 크기·길이·해상도·보관 기간·설치 ID 만 간다(제목·메모·닉네임·경로 없음).
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from lumia_briefing_room import paths
from lumia_briefing_room.appmode import resolve_mode
from lumia_briefing_room.config import _default_local_appdata, load_config, resolve_config_path
from lumia_briefing_room.share.client import ShareClient, ShareFailure
from lumia_briefing_room.telemetry.client import Endpoint
from lumia_briefing_room.telemetry.endpoint import bundled_endpoint, load_endpoint

log = logging.getLogger("lumia_briefing_room.share")

SWITCH_ENV = "LUMIA_SHARE_ENABLED"
SCHEMA_VERSION = 1
CONFIG_TTL_SEC = 3600
CONFIG_FAIL_TTL_SEC = 300
THUMBNAIL_WIDTH = 1280


def share_switch_on(environ=None, bundled: dict | None = None) -> bool:
    environ = os.environ if environ is None else environ
    value = environ.get(SWITCH_ENV)
    if value is not None and value.strip():
        return value.strip().lower() in ("1", "true", "yes", "on")
    bundled = bundled_endpoint() if bundled is None else bundled
    return bundled.get("share") is True


def default_links_path() -> Path:
    return _default_local_appdata() / paths.app_folder_name() / "share_links.json"


def default_work_dir() -> Path:
    return _default_local_appdata() / paths.app_folder_name() / "share_work"


@dataclass(frozen=True)
class Encoded:
    video: Path
    thumbnail: Path | None
    width: int
    height: int
    duration_sec: float


Encoder = Callable[..., Encoded]


class LinkStore:
    """이 PC 에서 공유한 링크(서버 목록을 못 받을 때와 클립별 '링크 복사'에 쓴다)."""

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()

    def load(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        return [item for item in data if isinstance(item, dict) and item.get("shareId")] if isinstance(data, list) else []

    def _write(self, items: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def add(self, item: dict) -> None:
        with self._lock:
            self._write([i for i in self.load() if i["shareId"] != item["shareId"]] + [item])

    def remove(self, share_id: str) -> None:
        with self._lock:
            self._write([i for i in self.load() if i["shareId"] != share_id])

    def keep_only(self, share_ids: set[str]) -> None:
        with self._lock:
            self._write([i for i in self.load() if i["shareId"] in share_ids])


def _iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _alive(item: dict, now_iso: str) -> bool:
    return str(item.get("expiresAt", "")) > now_iso


class ShareManager:
    def __init__(
        self,
        *,
        config_path: Path | None = None,
        encoder: Encoder | None = None,
        client_factory: Callable[[Endpoint], ShareClient] | None = None,
        links_path: Path | None = None,
        work_dir: Path | None = None,
        environ=None,
        bundled: dict | None = None,
        frozen: bool | None = None,
        install_id: Callable[[], str] | None = None,
        monotonic: Callable[[], float] = time.monotonic,
    ):
        self.config_path = config_path
        self._encoder = encoder
        self._client_factory = client_factory or ShareClient
        self.links = LinkStore(links_path or default_links_path())
        self.work_dir = work_dir or default_work_dir()
        self._environ = environ
        self._bundled = bundled
        self._frozen = paths.is_frozen() if frozen is None else frozen
        self._install_id = install_id
        self._monotonic = monotonic
        self._config: tuple[float, dict | None] | None = None
        self._config_lock = threading.Lock()
        self.jobs: dict[str, dict] = {}

    # ── 공통 ─────────────────────────────────────────────────────────

    def _cfg(self):
        return load_config(resolve_config_path(self.config_path))

    def _endpoint(self) -> Endpoint | None:
        return load_endpoint(self._cfg(), self._environ)

    def _install(self) -> str:
        if self._install_id:
            return self._install_id()
        from lumia_briefing_room.telemetry.sender import ensure_install_id

        return ensure_install_id(self.config_path)

    def _mode(self) -> str:
        return resolve_mode(self._cfg().app.mode, frozen=self._frozen)

    def _with_client(self, fn):
        endpoint = self._endpoint()
        if endpoint is None:
            raise ShareFailure("이 빌드에는 서버 연결 정보가 없어 공유할 수 없습니다")
        client = self._client_factory(endpoint)
        try:
            return fn(client)
        finally:
            try:
                client.close()
            except Exception:
                pass

    def _server_config(self) -> dict | None:
        with self._config_lock:
            now = self._monotonic()
            if self._config and now < self._config[0]:
                return self._config[1]
            try:
                config = self._with_client(lambda c: c.config())
                ttl = CONFIG_TTL_SEC
            except ShareFailure:
                config, ttl = None, CONFIG_FAIL_TTL_SEC
            self._config = (now + ttl, config)
            return config

    # ── 상태 ─────────────────────────────────────────────────────────

    def status(self) -> dict:
        if not share_switch_on(self._environ, self._bundled):
            return {"available": False, "reason": "off"}
        if self._endpoint() is None:
            return {"available": False, "reason": "no-endpoint"}
        config = self._server_config()
        if not config or config.get("enabled") is not True:
            return {"available": False, "reason": "server-off" if config else "unreachable"}
        return {
            "available": True,
            "lifetimes": [d for d in config.get("lifetimes", [30, 90]) if d in (30, 90)] or [30],
            "maxDurationSec": int(config.get("maxDurationSec") or 0),
            "maxBytes": int(config.get("maxBytes") or 0),
        }

    def link_for_clip(self, clip_id: str) -> dict | None:
        now = _iso_now()
        found = [i for i in self.links.load() if i.get("clipId") == clip_id and _alive(i, now)]
        return max(found, key=lambda i: i.get("createdAt", "")) if found else None

    # ── 공유 ─────────────────────────────────────────────────────────

    def start(self, *, clip_id: str, clip_uid: str | None, source: Path, duration_sec: float, lifetime_days: int) -> str:
        status = self.status()
        if not status["available"]:
            raise ShareFailure("지금은 공유할 수 없습니다")
        if lifetime_days not in status["lifetimes"]:
            raise ShareFailure("보관 기간은 30일 또는 90일입니다")
        if status["maxDurationSec"] and duration_sec > status["maxDurationSec"]:
            raise ShareFailure(f"{status['maxDurationSec']}초보다 긴 클립은 공유할 수 없습니다. 자르기로 줄인 뒤 공유해 주세요")
        if any(j["clipId"] == clip_id and j["state"] == "running" for j in self.jobs.values()):
            raise ShareFailure("이 클립은 이미 올리는 중입니다")
        job_id = secrets.token_hex(6)
        job = {"jobId": job_id, "clipId": clip_id, "state": "running", "stage": "encode", "progress": 0.0,
               "message": "", "link": None}
        self.jobs[job_id] = job
        args = dict(clip_id=clip_id, clip_uid=clip_uid, source=source, duration_sec=duration_sec, lifetime_days=lifetime_days)
        threading.Thread(target=self._run, args=(job,), kwargs=args, daemon=True).start()
        return job_id

    def run_sync(self, job: dict, **kwargs) -> None:
        self._run(job, **kwargs)

    def _run(self, job: dict, *, clip_id, clip_uid, source, duration_sec, lifetime_days) -> None:
        work = self.work_dir / job["jobId"]
        try:
            config = self._server_config() or {}
            work.mkdir(parents=True, exist_ok=True)
            encoded = self._encode(source, work, duration_sec, config, job)
            size = encoded.video.stat().st_size
            max_bytes = int(config.get("maxBytes") or 0)
            if max_bytes and size > max_bytes:
                raise ShareFailure(
                    f"다시 인코딩한 영상이 {size / 1e6:.0f}MB 로 공유 한도 {max_bytes / 1e6:.0f}MB 를 넘습니다. 클립을 줄여 주세요"
                )
            thumb_size = encoded.thumbnail.stat().st_size if encoded.thumbnail and encoded.thumbnail.exists() else 0
            install_id = self._install()
            payload = {
                "installId": install_id, "schemaVersion": SCHEMA_VERSION, "mode": self._mode(),
                "lifetimeDays": lifetime_days, "sizeBytes": size, "durationSec": round(encoded.duration_sec, 3),
                "width": encoded.width, "height": encoded.height, "thumbnailBytes": thumb_size,
            }
            job.update(stage="upload", progress=0.0)

            def upload(client: ShareClient) -> dict:
                ticket = client.create(payload)
                client.upload(ticket["uploadUrl"], encoded.video, "video/mp4",
                              lambda sent: job.update(progress=min(1.0, sent / size)))
                if thumb_size:
                    client.upload(ticket["thumbnailUploadUrl"], encoded.thumbnail, "image/jpeg")
                return client.complete(ticket["shareId"], install_id)

            info = self._with_client(upload)
            link = {
                "shareId": info["shareId"], "pageUrl": info["pageUrl"], "clipId": clip_id, "clipUid": clip_uid,
                "lifetimeDays": info.get("lifetimeDays", lifetime_days), "sizeBytes": info.get("sizeBytes", size),
                "durationSec": info.get("durationSec", payload["durationSec"]),
                "createdAt": info.get("createdAt") or _iso_now(), "expiresAt": info["expiresAt"],
            }
            self.links.add(link)
            job.update(state="done", stage="done", progress=1.0, link=link)
        except ShareFailure as exc:
            job.update(state="failed", message=exc.message)
        except Exception as exc:
            log.exception("클립 공유 실패: %s", clip_id)
            job.update(state="failed", message=f"공유하지 못했습니다 ({type(exc).__name__})")
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _encode(self, source: Path, work: Path, duration_sec: float, config: dict, job: dict) -> Encoded:
        encoder = self._encoder or encode_for_share
        return encoder(
            source, work, kbps=int(config.get("videoKbps") or 6000), max_height=int(config.get("maxHeight") or 1080),
            duration_sec=duration_sec, on_progress=lambda value: job.update(progress=value),
        )

    def job(self, job_id: str) -> dict | None:
        return self.jobs.get(job_id)

    # ── 내 링크 ─────────────────────────────────────────────────────

    def list_links(self) -> dict:
        local = self.links.load()
        by_id = {i["shareId"]: i for i in local}
        try:
            remote = self._with_client(lambda c: c.list(self._install()))
        except ShareFailure as exc:
            now = _iso_now()
            return {"links": [i for i in local if _alive(i, now)], "source": "local", "message": exc.message}
        self.links.keep_only({r.get("shareId") for r in remote})
        links = [{**by_id.get(r["shareId"], {}), **r} for r in remote if isinstance(r, dict) and r.get("shareId")]
        return {"links": links, "source": "server"}

    def delete(self, share_id: str) -> bool:
        deleted = self._with_client(lambda c: c.delete(self._install(), share_id))
        self.links.remove(share_id)
        return deleted


def encode_for_share(
    source: Path, work: Path, *, kbps: int, max_height: int, duration_sec: float,
    on_progress: Callable[[float], None] | None = None,
) -> Encoded:
    """디스코드가 바로 트는 H.264·AAC·faststart MP4 로 다시 인코딩하고 그 영상의 한 장면을 썸네일로 뽑는다."""
    from lumia_briefing_room.config import discover_ffmpeg
    from lumia_briefing_room.pipeline.clip import make_thumbnail
    from lumia_briefing_room.pipeline.proxy import create_proxy
    from lumia_briefing_room.video.vod import find_ffprobe, probe_video

    ffmpeg = discover_ffmpeg()
    if ffmpeg is None:
        raise ShareFailure("ffmpeg를 찾을 수 없어 공유용 영상을 만들 수 없습니다")
    video = work / "share.mp4"
    create_proxy(ffmpeg, source, video, height=max_height, crf=23, duration_sec=duration_sec,
                 on_progress=on_progress, bitrate_kbps=kbps)
    info = probe_video(video, ffprobe_path=find_ffprobe(ffmpeg))
    thumbnail = work / "share.jpg"
    try:
        make_thumbnail(video, thumbnail, duration_sec=info.duration_sec, offset_ratio=0.33,
                       width=min(THUMBNAIL_WIDTH, info.width), ffmpeg_path=ffmpeg)
    except Exception:
        log.warning("공유 썸네일을 만들지 못했다", exc_info=True)
        thumbnail = None
    return Encoded(video=video, thumbnail=thumbnail, width=info.width, height=info.height, duration_sec=info.duration_sec)
