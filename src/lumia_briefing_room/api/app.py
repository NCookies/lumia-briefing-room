"""로컬 전용 FastAPI 앱. (plan-ui.md §2) 127.0.0.1 에만 바인드해서 쓴다(SPEC §3)."""

import dataclasses
import functools
import json
import logging
import re
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from lumia_briefing_room import __version__, activity, autostart, native_dialog, paths, video_formats
from lumia_briefing_room.appmode import resolve_mode
from lumia_briefing_room.api.clips import find_clip, scan_clips, to_summary_dict
from lumia_briefing_room.api.unknown_clips import ensure_thumbnail as ensure_unknown_thumbnail
from lumia_briefing_room.api.unknown_clips import summary_of as summary_of_unknown
from lumia_briefing_room.pipeline.clip_files import find_unknown, unknown_videos
from lumia_briefing_room.pipeline.clip_uid import ensure_clip_uid
from lumia_briefing_room.api.export import (
    export_video,
    is_valid_folder_name,
    list_roots,
    list_subdirs,
    parent_of,
)
from lumia_briefing_room.api.admin_routes import register_admin_routes
from lumia_briefing_room.api.analysis_queue import AnalysisQueue, enqueue, with_position
from lumia_briefing_room.api.backfill_routes import register_backfill_routes
from lumia_briefing_room.api.disk_routes import register_disk_routes
from lumia_briefing_room.api.category_routes import register_category_routes
from lumia_briefing_room.api.clip_cleanup_routes import register_clip_cleanup_routes
from lumia_briefing_room.pipeline.game_removal import FILES_BUSY
from lumia_briefing_room.api.game_routes import register_game_routes
from lumia_briefing_room.api.onboarding import register_onboarding_routes
from lumia_briefing_room.api.app_info_routes import register_app_info_routes
from lumia_briefing_room.api.telemetry_routes import register_telemetry_routes
from lumia_briefing_room.api.update_routes import register_update_routes
from lumia_briefing_room.api.library_routes import register_library_routes
from lumia_briefing_room.api.share_routes import register_share_routes
from lumia_briefing_room.api.storage_routes import register_storage_routes
from lumia_briefing_room.api.vods import register_vod_routes
from lumia_briefing_room.api.filters import ClipQuery, filter_clip_summaries, sort_clip_summaries
from lumia_briefing_room.config import (
    BUDGET_VERSION,
    Config,
    RetentionConfig,
    discover_ffmpeg,
    dataclass_from_camel_dict,
    dataclass_to_camel_dict,
    load_config,
    resolve_paths,
    save_config,
)
from lumia_briefing_room.pipeline.game_records import (
    delete_record,
    game_key,
    load_records,
    records_dir_for,
)
from lumia_briefing_room.pipeline.label_archive import archive_dir_for
from lumia_briefing_room.pipeline.label_note import normalize_label_note, normalize_memo
from lumia_briefing_room.pipeline.cleanup import remove_orphan_result_images
from lumia_briefing_room.pipeline import storage_budget
from lumia_briefing_room.pipeline.cleanup_registry import registry as cleanup_preview_registry
from lumia_briefing_room.pipeline.clip_assets import (
    resolve_character_portrait,
    resolve_result_image,
    resolve_thumbnail,
)
from lumia_briefing_room.pipeline.delete_helper import delete_clip
from lumia_briefing_room.pipeline.library_startup import adopt_default_root, migrate_legacy_layout
from lumia_briefing_room.pipeline.legacy_trash import count_legacy_trash, recycle_legacy_trash, restore_legacy_trash
from lumia_briefing_room.pipeline.move_clips import MoveError, execute_move, plan_move
from lumia_briefing_room.pipeline.proxy import create_proxy, is_proxy_fresh, proxy_file, remove_orphan_proxies
from lumia_briefing_room.pipeline.proxy_queue import DIRECT, PREFETCH, PriorityGate, Ticket
from lumia_briefing_room.pipeline.game_files import GameNotFound, update_game
from lumia_briefing_room.pipeline.game_store import game_key as store_game_key
from lumia_briefing_room.pipeline.reprocess import GameRef, ReprocessError, clear_saved_marks, reprocess_game
from lumia_briefing_room.pipeline.trim import split_clip, trim_clip, validate_range, validate_ranges
from lumia_briefing_room.steam_paths import resolve_recording_root


client_log = logging.getLogger("lumia_briefing_room.client")
_CLIENT_LOG_LIMIT = 4000


class ClientLog(BaseModel):
    message: str
    level: str = "error"
    stack: str | None = None
    url: str | None = None
    time: str | None = None


def _deep_merge(base: dict, overrides: dict) -> dict:
    """overrides 를 base 위에 재귀적으로 얹는다. 없는 키는 base 값을 그대로 둔다."""
    result = dict(base)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _serialize(clip_summary) -> dict:
    meta = dict(clip_summary.meta)
    meta["id"] = clip_summary.id
    meta["sizeBytes"] = clip_summary.size_bytes
    return meta


def read_boundaries(cfg: Config):
    """Player.log 에서 경기 시작/종료 시각 목록을 읽는다(다시 분석할 게임의 종료 시각을 찾는 데 쓴다)."""
    from datetime import datetime

    from lumia_briefing_room.cli.watch import default_player_log_dir
    from lumia_briefing_room.pipeline.watcher import discover_backlog

    log_dir = cfg.watch.player_log or default_player_log_dir()
    return discover_backlog(
        log_dir / "Player.log", log_dir / "Player-prev.log", local_tz=datetime.now().astimezone().tzinfo
    )


def _notify_recording_root_changed(app: FastAPI) -> None:
    """돌고 있는 감시가 새 녹화 폴더를 쓰게 한다. 실패해도 설정 저장은 성공으로 돌려준다."""
    callback = getattr(app.state, "on_recording_root_changed", None)
    if callback is None:
        return
    try:
        callback()
    except Exception:
        logging.getLogger("lumia_briefing_room").exception("녹화 폴더를 바꿨는데 감시를 다시 시작하지 못했다")


def _clips_dir(app: FastAPI) -> Path:
    """스팀 클립 정보(json·썸네일·라벨·게임 기록)가 있는 앱 데이터 폴더. 영상은 `_video_roots` 아래에 있다."""
    return resolve_paths(app.state.config.paths).library_steam


def _video_roots(app: FastAPI) -> tuple[Path, ...]:
    return resolve_paths(app.state.config.paths).clip_roots


def _source_root(app: FastAPI, source: str) -> Path:
    resolved = resolve_paths(app.state.config.paths)
    if source == "steam":
        return resolved.library_steam
    if source == "vod":
        return resolved.library_vod
    raise HTTPException(400, "source 는 steam 또는 vod 여야 합니다")


def _locate(app: FastAPI, clip_id: str):
    """클립 ID 로 스팀·다시보기 폴더를 모두 찾는다. ID 가 겹치지 않으므로(다시보기는 vod_ 로 시작) 나머지 라우트는 그대로 쓴다.

    (그 클립이 있는 폴더, 클립) 을 돌려준다.
    """
    resolved = resolve_paths(app.state.config.paths)
    for root in (resolved.library_steam, resolved.library_vod):
        clip = find_clip(root, clip_id, resolved.clip_roots)
        if clip is not None:
            return root, clip
    unknown = find_unknown(clip_id, (resolved.library_steam, resolved.library_vod), resolved.clip_roots)
    if unknown is not None:
        return resolved.library_steam, summary_of_unknown(unknown, resolved.library_steam, discover_ffmpeg())
    return None


def create_app(cfg: Config, *, config_path: Path | None = None) -> FastAPI:
    app = FastAPI(title="Lumia Briefing Room API")

    @app.exception_handler(PermissionError)
    def _files_busy(_request, _exc):
        """어느 삭제 경로든 파일이 사용 중이면 500 대신 같은 안내(409)로 답한다 - 경로마다 따로 막지 않는다(삭제 원칙)."""
        return JSONResponse({"detail": FILES_BUSY}, status_code=409)
    app.state.config = cfg
    app.state.config_path = config_path
    app.state.log_dir = None
    app.state.on_recording_root_changed = None
    app.state.watch_failures = None
    app.state.analysis_queue = AnalysisQueue(gate=lambda: not any(t["kind"] == "watch" for t in activity.registry.snapshot()))
    lock = threading.RLock()
    app.state.lock = lock
    app.state.request_count = 0
    cfg = adopt_default_root(cfg, config_path)
    app.state.config = cfg
    migrate_legacy_layout(cfg)

    @app.middleware("http")
    async def count_api_requests(request, call_next):
        """열려 있는 화면(탭)이 서버를 부르고 있는지 앱이 알 수 있게 API 요청 수를 센다(업데이트 뒤 새 창을 띄울지 판단)."""
        if request.url.path.startswith("/api/"):
            request.app.state.request_count += 1
        return await call_next(request)
    jobs: dict[str, dict] = {}

    def locked(fn):
        """클립 파일을 읽거나 옮기거나 지우는 요청은 한 번에 하나씩 처리한다. 동시에 지우는 요청끼리 부딪혀 500 이 나던 문제를 막는다."""

        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            with lock:
                return fn(*args, **kwargs)

        return wrapper

    @app.get("/api/clips")
    @locked
    def list_clips(
        tags: str = "",
        dayNight: str | None = None,
        gameMode: str | None = None,
        pinned: bool = False,
        minPvpScore: float | None = None,
        label: str | None = None,
        sort: str | None = None,
        source: str = "steam",
        q: str | None = None,
    ):
        resolved = resolve_paths(app.state.config.paths)
        if source in ("all", "other"):
            libraries = (resolved.library_steam, resolved.library_vod)
            summaries = [] if source == "other" else [c for lib in libraries for c in scan_clips(lib, resolved.clip_roots)]
            ffmpeg = discover_ffmpeg()
            summaries += [
                summary_of_unknown(u, resolved.library_steam, ffmpeg)
                for u in unknown_videos(libraries, resolved.clip_roots)
            ]
        else:
            summaries = scan_clips(_source_root(app, source), _video_roots(app))
        for clip in summaries:
            if not clip.meta.get("clipUid") and not clip.meta.get("unknownVideo"):
                try:
                    ensure_clip_uid(clip.meta_path)
                except (OSError, ValueError):
                    logging.getLogger("lumia_briefing_room").warning("clipUid 를 채우지 못했다: %s", clip.meta_path, exc_info=True)
        query = ClipQuery(
            tags=[t for t in tags.split(",") if t],
            day_night=dayNight,
            game_mode=gameMode,
            pinned_only=pinned,
            min_pvp_score=minPvpScore,
            label=label,
            title_query=q,
        )
        filtered = sort_clip_summaries(filter_clip_summaries(summaries, query), sort)
        return [_serialize(c) for c in filtered]

    @app.get("/api/clips/{clip_id}")
    def get_clip(clip_id: str):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        return _serialize(found[1])

    @app.patch("/api/clips/{clip_id}")
    @locked
    def patch_clip(clip_id: str, body: dict):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        clip = found[1]
        if "userLabel" in body and body["userLabel"] not in (None, "pvp", "pve"):
            raise HTTPException(400, "라벨은 교전(pvp), 그 외(pve), 해제(null)만 지정할 수 있습니다")
        meta = {**clip.meta, **{k: v for k, v in body.items() if k in ("title", "pinned", "userLabel")}}
        if "labelNote" in body:
            try:
                meta["labelNote"] = normalize_label_note(body["labelNote"])
            except ValueError as e:
                raise HTTPException(400, str(e))
        if "memo" in body:
            try:
                memo = normalize_memo(body["memo"])
            except ValueError as e:
                raise HTTPException(400, str(e))
            meta["memo"] = memo
        if "userLabel" in body:
            meta["labelSource"] = "user" if body["userLabel"] is not None else None
            meta["labelConflict"] = False
            if body["userLabel"] is None:
                meta["labelNote"] = None
                meta["labeledAt"] = None
            elif body["userLabel"] != clip.meta.get("userLabel") or not clip.meta.get("labeledAt"):
                meta["labeledAt"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if "matchResult" in body:
            incoming = body["matchResult"] or {}
            if not isinstance(incoming, dict):
                raise HTTPException(400, "matchResult 형식이 올바르지 않습니다")
            unknown = set(incoming) - {"placement", "outcome"}
            if unknown:
                raise HTTPException(400, f"고칠 수 없는 값입니다: {sorted(unknown)}")
            if "placement" in incoming and not isinstance(incoming["placement"], (int, type(None))):
                raise HTTPException(400, "순위는 정수여야 합니다")
            meta["matchResult"] = {**(clip.meta.get("matchResult") or {}), **incoming}
            meta["matchResultSource"] = "manual"
        if "matchResultSource" in body and body["matchResultSource"] is None:
            meta["matchResultSource"] = None
        meta.pop("unknownVideo", None)
        clip.meta_path.parent.mkdir(parents=True, exist_ok=True)
        clip.meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        if "pinned" in body:
            cleanup_preview_registry.notify_clips_changed()
        return meta | {"id": clip_id}

    @app.delete("/api/clips/{clip_id}")
    @locked
    def delete(clip_id: str):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        clips_dir, clip = found
        proxy = proxy_file(proxy_cache_dir(), clip_id)
        delete_clip(
            clip.meta_path,
            mode=current_config().ui.delete_mode,
            archive_dir=archive_dir_for(clips_dir),
            records_dir=records_dir_if_kept(clips_dir),
            proxy=proxy if proxy.exists() else None,
            video=clip.video,
        )
        remove_orphan_result_images(clips_dir)
        remove_orphan_proxies(clips_dir, directory=proxy_cache_dir(), alive=alive_clip_ids())
        return {"id": clip_id, "deleted": True}

    def proxy_cache_dir() -> Path:
        return resolve_paths(current_config().paths).proxy_cache

    def alive_clip_ids() -> set[str]:
        resolved = resolve_paths(current_config().paths)
        return {c.id for root in (resolved.library_steam, resolved.library_vod) for c in scan_clips(root, resolved.clip_roots)}

    def records_dir_if_kept(clips_dir: Path) -> Path | None:
        if clips_dir != _clips_dir(app) or not current_config().retention.keep_game_records:
            return None
        return records_dir_for(clips_dir)

    @app.get("/api/games/records")
    @locked
    def list_game_records():
        """클립이 다 지워진 경기의 기록. 살아있는 클립이 있는 경기는 그 클립이 게임 행을 그리므로 뺀다."""
        clips_dir = _clips_dir(app)
        live = {game_key(c.meta.get("sessionDir"), c.meta.get("matchStartUtc")) for c in scan_clips(clips_dir, _video_roots(app))}
        return [r for r in load_records(records_dir_for(clips_dir)) if r["id"] not in live]

    def _record_image(record_id: str) -> Path:
        if not re.fullmatch(r"[0-9A-Za-z._-]+", record_id) or record_id.startswith("."):
            raise HTTPException(404, "게임 기록을 찾을 수 없습니다")
        path = records_dir_for(_clips_dir(app)) / f"{record_id}.jpg"
        if not path.exists():
            raise HTTPException(404, "결과 화면 이미지가 없습니다")
        return path

    @app.get("/api/games/records/{record_id}/result-image")
    def game_record_image(record_id: str):
        return FileResponse(_record_image(record_id), media_type="image/jpeg")

    @app.delete("/api/games/records/{record_id}")
    @locked
    def delete_game_record(record_id: str):
        if not re.fullmatch(r"[0-9A-Za-z._-]+", record_id) or record_id.startswith("."):
            raise HTTPException(404, "게임 기록을 찾을 수 없습니다")
        if not delete_record(records_dir_for(_clips_dir(app)), record_id):
            raise HTTPException(404, "게임 기록을 찾을 수 없습니다")
        return {"id": record_id, "deleted": True}

    def find_any(clip_id: str):
        found = _locate(app, clip_id)
        return found[1] if found else None

    @app.get("/api/clips/{clip_id}/video")
    def video(clip_id: str, request: Request, proxy: int = 0):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        root, clip = found
        source = clip.video
        if not proxy:
            return _serve_range(source, request, media_type="video/mp4")
        proxied = proxy_file(proxy_cache_dir(), clip_id)
        if not is_proxy_fresh(proxied, source):
            raise HTTPException(409, "재생용 영상이 아직 없습니다")
        return _serve_range(proxied, request, media_type="video/mp4")

    proxy_jobs: dict[str, dict] = {}
    proxy_gate = PriorityGate()

    def _proxy_files(clip_id: str):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        root, clip = found
        return clip, clip.video, proxy_file(proxy_cache_dir(), clip_id)

    @app.get("/api/clips/{clip_id}/proxy")
    def proxy_status(clip_id: str):
        _, source, out = _proxy_files(clip_id)
        if is_proxy_fresh(out, source):
            return {"state": "ready", "progress": 1.0}
        job = proxy_jobs.get(clip_id)
        if job:
            return {"state": job["state"], "progress": job["progress"], "message": job["message"]}
        return {"state": "none", "progress": 0.0}

    @app.post("/api/clips/{clip_id}/proxy")
    def proxy_start(clip_id: str, prefetch: int = 0):
        """HEVC 를 못 재생하는 PC 용 H.264 재생 사본을 백그라운드로 만든다. 처음 재생하려고 할 때 부른다.

        prefetch=1 은 다음 클립을 미리 만들어 두는 요청이라, 직접 요청보다 뒤에서 기다린다."""
        clip, source, out = _proxy_files(clip_id)
        if is_proxy_fresh(out, source):
            return JSONResponse({"state": "ready", "progress": 1.0}, status_code=200)
        settings = current_config().encode.proxy
        if prefetch and not settings.prefetch:
            return JSONResponse({"state": "none", "progress": 0.0}, status_code=200)
        existing = proxy_jobs.get(clip_id)
        if existing and existing["state"] == "running":
            if not prefetch:
                proxy_gate.promote(existing["ticket"], DIRECT)
            return JSONResponse({"state": "running", "progress": existing["progress"]}, status_code=202)
        ffmpeg = discover_ffmpeg()
        if ffmpeg is None:
            raise HTTPException(503, "ffmpeg를 찾을 수 없습니다")
        ticket = Ticket(clip_id, PREFETCH if prefetch else DIRECT)
        job = {"state": "running", "progress": 0.0, "message": "", "ticket": ticket}
        proxy_jobs[clip_id] = job
        duration = float(clip.meta.get("durationSec") or 0)

        def on_progress(value: float) -> None:
            job["progress"] = value

        def run() -> None:
            with proxy_gate.slot(ticket):
                try:
                    create_proxy(
                        ffmpeg, source, out, height=settings.height, crf=settings.crf,
                        duration_sec=duration, on_progress=on_progress,
                    )
                except Exception as exc:
                    logging.getLogger("lumia_briefing_room.proxy").exception("재생용 프록시 생성 실패: %s", clip_id)
                    job.update(state="failed", message=str(exc) or type(exc).__name__)
                else:
                    proxy_jobs.pop(clip_id, None)

        threading.Thread(target=run, daemon=True).start()
        return JSONResponse({"state": "running", "progress": 0.0}, status_code=202)

    @app.get("/api/clips/{clip_id}/thumbnail")
    def thumbnail(clip_id: str):
        clip = find_any(clip_id)
        if clip is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        thumb = resolve_thumbnail(clip.meta_path, clip.meta)
        if clip.meta.get("unknownVideo") or (clip.meta.get("videoFingerprint") and (thumb is None or not thumb.exists())):
            thumb = ensure_unknown_thumbnail(clip, current_config().encode, discover_ffmpeg()) or thumb
        if thumb is None or not thumb.exists():
            raise HTTPException(404, "썸네일이 없습니다")
        return FileResponse(thumb, media_type="image/jpeg")

    @app.get("/api/clips/{clip_id}/result-image")
    def result_image(clip_id: str):
        clip = find_any(clip_id)
        if clip is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        path = resolve_result_image(clip.meta_path, clip.meta)
        if path is None or not path.exists():
            raise HTTPException(404, "결과 화면 이미지가 없습니다")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/clips/{clip_id}/character-portrait/{slot}")
    def character_portrait(clip_id: str, slot: str):
        if slot not in ("me", "teammate1", "teammate2"):
            raise HTTPException(404, "잘못된 초상화 자리입니다")
        clip = find_any(clip_id)
        if clip is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        path = resolve_character_portrait(clip.meta_path, clip.meta, slot)
        if path is None or not path.exists():
            raise HTTPException(404, "초상화 이미지가 없습니다")
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/api/fs/dirs")
    def fs_dirs(path: str = ""):
        if not path:
            return {"path": "", "parent": None, "dirs": list_roots()}
        target = Path(path)
        if not target.is_dir():
            raise HTTPException(404, "폴더를 찾을 수 없습니다")
        try:
            dirs = list_subdirs(target)
        except OSError as e:
            raise HTTPException(403, f"폴더를 열 수 없습니다: {e}")
        return {"path": str(target), "parent": parent_of(target), "dirs": dirs}

    @app.post("/api/fs/pick-folder")
    def fs_pick_folder(body: dict):
        """윈도우 폴더 선택 창을 서버가 띄우고 고른 경로를 돌려준다. 취소하면 path 가 null."""
        try:
            chosen = native_dialog.pick_folder(str(body.get("initial") or ""), str(body.get("title") or "폴더 선택"))
        except OSError as e:
            raise HTTPException(500, f"폴더 선택 창을 열 수 없습니다: {e}")
        return {"path": chosen}

    @app.post("/api/fs/pick-videos")
    def fs_pick_videos(body: dict):
        try:
            chosen = native_dialog.pick_video_files(str(body.get("initial") or ""))
        except OSError as e:
            raise HTTPException(500, f"파일 선택 창을 열 수 없습니다: {e}")
        return {"paths": chosen}

    @app.post("/api/fs/mkdir")
    def fs_mkdir(body: dict):
        base = Path(str(body.get("path", "")))
        name = str(body.get("name", ""))
        if not is_valid_folder_name(name):
            raise HTTPException(400, "폴더 이름이 올바르지 않습니다")
        if not base.is_dir():
            raise HTTPException(404, "폴더를 찾을 수 없습니다")
        created = base / name
        created.mkdir(exist_ok=True)
        return {"path": str(created)}

    @app.post("/api/clips/{clip_id}/export")
    def export_clip(clip_id: str, body: dict):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        clip = found[1]
        directory = Path(str(body.get("dir", "")))
        if not directory.is_dir():
            raise HTTPException(404, "저장할 폴더를 찾을 수 없습니다")
        stem = str(body.get("filename") or clip.meta.get("title") or clip_id)
        if stem.lower().endswith(".mp4"):
            stem = stem[:-4]
        saved = export_video(clip.video, directory, stem)
        put_config({"paths": {"exportDefault": str(directory)}})
        return {"path": str(saved)}

    def current_config() -> Config:
        """설정 파일이 진실이다 — 워처가 닉네임을 학습해 파일에 쓰기 때문에 메모리 사본만 믿으면 그 값을 덮어쓴다."""
        path = app.state.config_path
        if path is not None and path.exists():
            app.state.config = load_config(path)
        return app.state.config

    @app.post("/api/clips/{clip_id}/trim")
    @locked
    def trim(clip_id: str, body: dict):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        clip_root, clip = found
        if clip.meta.get("unknownVideo"):
            raise HTTPException(409, "이 앱이 만든 클립이 아니라 자르거나 나눌 수 없습니다. 먼저 내보내기로 복사해 쓰세요")
        try:
            start, end = float(body["start"]), float(body["end"])
            validate_range(start, end, float(clip.meta.get("durationSec", 0.0)))
        except (KeyError, TypeError):
            raise HTTPException(400, "시작과 끝 시각을 숫자로 지정해야 합니다")
        except ValueError as e:
            raise HTTPException(400, str(e))
        ffmpeg = discover_ffmpeg()
        if ffmpeg is None:
            raise HTTPException(503, "ffmpeg를 찾을 수 없습니다")
        try:
            trim_clip(
                clip.meta_path, start, end, ffmpeg_path=ffmpeg, thumbnail=current_config().encode.thumbnail, video=clip.video
            )
        except (OSError, subprocess.CalledProcessError) as e:
            raise HTTPException(500, f"자르기에 실패했습니다: {e}")
        return _serialize(find_clip(clip_root, clip_id, _video_roots(app)))

    @app.post("/api/clips/{clip_id}/split")
    @locked
    def split(clip_id: str, body: dict):
        found = _locate(app, clip_id)
        if found is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        clip_root, clip = found
        if clip.meta.get("unknownVideo"):
            raise HTTPException(409, "이 앱이 만든 클립이 아니라 자르거나 나눌 수 없습니다. 먼저 내보내기로 복사해 쓰세요")
        try:
            ranges = [(float(r["start"]), float(r["end"])) for r in body["ranges"]]
            validate_ranges(ranges, float(clip.meta.get("durationSec", 0.0)))
        except (KeyError, TypeError):
            raise HTTPException(400, "구간 목록(ranges)을 시작·끝 숫자로 지정해야 합니다")
        except ValueError as e:
            raise HTTPException(400, str(e))
        ffmpeg = discover_ffmpeg()
        if ffmpeg is None:
            raise HTTPException(503, "ffmpeg를 찾을 수 없습니다")
        try:
            pieces = split_clip(
                clip.meta_path, ranges, ffmpeg_path=ffmpeg,
                thumbnail=current_config().encode.thumbnail,
                delete_mode=current_config().ui.delete_mode, archive_dir=archive_dir_for(clip_root), video=clip.video,
            )
        except (OSError, subprocess.CalledProcessError) as e:
            raise HTTPException(500, f"자르기에 실패했습니다: {e}")
        return [_serialize(find_clip(clip_root, p.stem, _video_roots(app))) for p in pieces]

    @app.get("/api/legacy-trash")
    @locked
    def legacy_trash_status():
        resolved = resolve_paths(current_config().paths)
        return {"count": count_legacy_trash(resolved.clips_steam, resolved.clips_vod)}

    @app.post("/api/legacy-trash/migrate")
    @locked
    def legacy_trash_migrate(body: dict):
        action = body.get("action")
        if action not in ("restore", "recycle"):
            raise HTTPException(400, "action 은 restore 또는 recycle 이어야 합니다")
        resolved = resolve_paths(current_config().paths)
        fn = restore_legacy_trash if action == "restore" else recycle_legacy_trash
        migrated = sum(fn(root) for root in (resolved.clips_steam, resolved.clips_vod))
        migrate_legacy_layout(current_config())
        return {"migrated": migrated}

    @app.post("/api/games/reprocess", status_code=202)
    def start_reprocess(body: dict):
        clip_id = body.get("clipId")
        if not clip_id:
            raise HTTPException(400, "다시 분석할 게임의 클립을 지정해야 합니다")
        clip = find_clip(_clips_dir(app), clip_id, _video_roots(app))
        if clip is None:
            raise HTTPException(404, "클립을 찾을 수 없습니다")
        ffmpeg = discover_ffmpeg()
        if ffmpeg is None:
            raise HTTPException(503, "ffmpeg를 찾을 수 없습니다")
        cfg = current_config()
        recording_root = resolve_recording_root(cfg.paths.steam_recording)
        if recording_root is None:
            raise HTTPException(503, "스팀 녹화 폴더를 찾을 수 없습니다")

        ref = GameRef(session_name=clip.meta["sessionDir"], match_start=clip.meta["matchStartUtc"])
        key = f"{ref.session_name}|{ref.match_start}"
        clips_dir = _clips_dir(app)
        resolved_paths = resolve_paths(cfg.paths)
        match_start = None
        try:
            match_start = datetime.fromisoformat(ref.match_start.replace("Z", "+00:00"))
            label = f"게임 다시 분석 중 ({match_start.astimezone().strftime('%m/%d %H:%M')} 시작)"
        except ValueError:
            label = "게임 다시 분석 중"

        def forget_dropped(clip_ids: list[str]) -> None:
            if match_start is None:
                return
            try:
                update_game(resolved_paths.games_steam, store_game_key(match_start), lambda data: clear_saved_marks(data, clip_ids))
            except (GameNotFound, ValueError, OSError):
                logging.getLogger("lumia_briefing_room").warning("만들지 않은 클립의 저장됨 표시를 떼지 못했다: %s", key, exc_info=True)

        def run(job: dict) -> None:
            job.update(state="running")
            try:
                with activity.registry.track("reprocess", label):
                    written = reprocess_game(
                        clips_dir=clips_dir, ref=ref, recording_root=recording_root,
                        boundaries=read_boundaries(cfg), cfg=cfg, ffmpeg_path=ffmpeg, guard=lock,
                        video_dir=resolved_paths.clips_steam, video_roots=resolved_paths.clip_roots,
                        staging_root=resolved_paths.staging_clips, on_dropped=forget_dropped,
                    )
                job.update(state="done", clips=len(written))
            except ReprocessError as e:
                job.update(state="error", message=str(e))
            except Exception as e:
                job.update(state="error", message=f"다시 분석에 실패했습니다: {e}")

        job = enqueue(app.state.analysis_queue, jobs, key, label, run, {"message": "", "clips": 0}, queue_key=f"reprocess:{key}")
        return {"key": key, "position": with_position(app.state.analysis_queue, f"reprocess:{key}", job)["position"]}

    @app.get("/api/games/reprocess/{key:path}")
    def reprocess_status(key: str):
        if key not in jobs:
            raise HTTPException(404, "분석 작업을 찾을 수 없습니다")
        return with_position(app.state.analysis_queue, f"reprocess:{key}", jobs[key])

    @app.post("/api/cleanup")
    @locked
    def cleanup(body: dict):
        """`dryRun` 이면 계획만. `retention`(일부 키)을 주면 저장하지 않고 그 값으로 계획한다(자동 정리를 켜기 전 확인 창)."""
        cfg = current_config()
        dry_run = bool(body.get("dryRun"))
        if dry_run:
            override = body.get("retention")
            retention = (
                dataclass_from_camel_dict(RetentionConfig, _deep_merge(dataclass_to_camel_dict(cfg.retention), override))
                if isinstance(override, dict) else None
            )
            plan = storage_budget.plan(cfg, retention)
        else:
            plan = storage_budget.run(cfg)
        return {**storage_budget.describe(plan), "applied": not dry_run and cfg.retention.auto_clean_enabled}

    @app.get("/api/cleanup/usage")
    def get_cleanup_usage():
        """용량 막대: 한도에 세는 양(풀영상 + 새 규칙이면 `자동 보관` 클립)과 한도. 정리와 같은 항목에서 센다."""
        return storage_budget.usage(current_config())

    def rule_state() -> dict:
        cfg = current_config()
        new_rule = dataclasses.replace(cfg.retention, budget_version=BUDGET_VERSION)
        pending = cfg.retention.auto_clean_enabled and cfg.retention.budget_version < BUDGET_VERSION
        return {
            "pending": pending,
            "budgetVersion": cfg.retention.budget_version,
            "preview": storage_budget.describe(storage_budget.plan(cfg, new_rule)) if pending else None,
            "usage": storage_budget.usage(cfg, new_rule) if pending else None,
        }

    @app.get("/api/cleanup/rule")
    @locked
    def get_cleanup_rule():
        """이전 버전에서 자동 정리를 켜 두었던 사용자가 아직 새 규칙(`자동 보관` 클립도 한도에 셈)을 확인하지 않았는가와, 새 규칙이면 지워질 것."""
        return rule_state()

    @app.post("/api/cleanup/rule")
    @locked
    def accept_cleanup_rule(body: dict | None = None):
        """새 규칙을 받아들인다. `maxTotalGb` 를 주면 한도도 같이 바꾼다. 다음 정리부터 새 규칙이다."""
        change: dict = {"budgetVersion": BUDGET_VERSION}
        if body and "maxTotalGb" in body:
            change["maxTotalGb"] = body["maxTotalGb"]
        put_config({"retention": change})
        return rule_state()

    @app.get("/api/activity")
    def get_activity():
        return {"tasks": activity.registry.snapshot()}

    @app.get("/api/watch/failures")
    def get_watch_failures():
        """실시간 감시가 매치를 처리하다 실패한 내역 - 새로고침해도 남아있다(watch_failures.py).

        감시가 아직 시작되지 않았으면(watch_failures 가 None) 빈 목록을 돌려준다.
        """
        tracker = app.state.watch_failures
        return {"failures": tracker.list() if tracker is not None else []}

    @app.post("/api/watch/failures/{key}/retry")
    def retry_watch_failure(key: str):
        """"계속하기": 다음 폴링에서 재시도 횟수 제한과 무관하게 그 매치를 바로 다시 시도하게 한다."""
        tracker = app.state.watch_failures
        if tracker is None:
            raise HTTPException(409, "실시간 감시가 실행 중이 아닙니다")
        tracker.request_retry(key)
        return {"key": key, "retrying": True}

    @app.get("/api/cleanup/preview")
    def get_cleanup_preview():
        """다음 자동 정리 때 풀영상이 지워질 게임(경기 키)의 이유·예정 시각. (plan-ui.md §0 "자동 정리 삭제 예정 표시")

        화면이 매번 요청할 때 dry-run 을 새로 돌리지 않고, cleanup_preview_registry 가
        클립 변경 시점마다 미리 계산해 둔 결과를 그대로 읽기만 한다.
        """
        return cleanup_preview_registry.snapshot()

    @app.get("/api/app-info")
    def get_app_info():
        return {
            "version": __version__,
            "mode": resolve_mode(current_config().app.mode, frozen=paths.is_frozen()),
            "videoFormats": {
                "supported": video_formats.sorted_extensions(),
                "verified": sorted(video_formats.VERIFIED_EXTENSIONS),
            },
        }

    @app.get("/api/config")
    def get_config():
        return dataclass_to_camel_dict(current_config())

    @app.put("/api/config")
    def put_config(body: dict):
        retention = body.get("retention")
        if isinstance(retention, dict) and retention.get("autoCleanEnabled") is True and not current_config().retention.auto_clean_enabled:
            body = {**body, "retention": {**retention, "budgetVersion": BUDGET_VERSION}}
        current = dataclass_to_camel_dict(current_config())
        merged = _deep_merge(current, body)
        new_cfg = dataclass_from_camel_dict(Config, merged)
        app.state.config = new_cfg
        if app.state.config_path is not None:
            save_config(new_cfg, app.state.config_path)
        if "steamRecording" in (body.get("paths") or {}):
            _notify_recording_root_changed(app)
        if "autoStart" in (body.get("ui") or {}):
            # 설정 파일만 고치면 다음 실행 때까지 레지스트리가 그대로라, 옵션에서 끈 뒤에도 한 번 더 자동 실행된다.
            autostart.apply_setting(new_cfg)
        if "retention" in body:
            cleanup_preview_registry.notify_clips_changed()
        return dataclass_to_camel_dict(new_cfg)

    move_job: dict = {"state": "idle", "doneBytes": 0, "totalBytes": 0, "moved": 0, "message": ""}

    @app.post("/api/clips-dir/move", status_code=202)
    def move_clips(body: dict):
        """클립 저장 폴더를 새 위치로 바꾸면서 기존 클립도 백그라운드로 옮긴다. 진행률은 GET /api/clips-dir/move 로 본다.

        옮기지 못하면 설정은 그대로 둔다.
        """
        source, raw = body.get("source"), str(body.get("path") or "").strip()
        if source not in ("steam", "vod"):
            raise HTTPException(400, "source 는 steam 또는 vod 여야 합니다")
        if not raw:
            raise HTTPException(400, "새 폴더를 지정해야 합니다")
        if move_job["state"] == "running":
            raise HTTPException(409, "이미 클립을 옮기는 중입니다")
        if app.state.analysis_queue.busy():
            raise HTTPException(409, "게임을 분석하는 중에는 클립을 옮길 수 없습니다. 끝난 뒤 다시 시도하세요")
        resolved = resolve_paths(current_config().paths)
        old = resolved.clips_steam if source == "steam" else resolved.clips_vod
        try:
            plan = plan_move(old, Path(raw))
        except MoveError as e:
            raise HTTPException(409, str(e))
        config_key = "clips" if source == "steam" else "vodClips"
        move_job.update(
            state="running", doneBytes=0, totalBytes=plan.total_bytes if plan else 0, moved=0, message=""
        )

        def progress(done: int, total: int) -> None:
            move_job.update(doneBytes=done, totalBytes=total)

        def run() -> None:
            try:
                with lock:
                    moved = execute_move(plan, progress) if plan else 0
                    put_config({"paths": {config_key: raw}})
                move_job.update(state="done", moved=moved)
            except OSError as e:
                move_job.update(
                    state="error", message=f"클립을 옮기는 중 실패했습니다. 남은 클립은 기존 폴더에 있으니 다시 시도하세요: {e}"
                )
            except Exception as e:
                logging.getLogger("lumia_briefing_room.move").exception("클립 폴더 이동 실패")
                move_job.update(state="error", message=str(e))

        threading.Thread(target=run, daemon=True).start()
        return dict(move_job)

    @app.get("/api/clips-dir/move")
    def move_clips_status():
        return dict(move_job)

    @app.post("/api/client-log", status_code=204)
    def post_client_log(body: ClientLog):
        """브라우저에서 난 오류를 서버 로그 파일에 [client] 접두로 남긴다(개발용, plan-ui.md §6)."""
        parts = [body.message, body.stack, body.url]
        text = " | ".join(p for p in parts if p)[:_CLIENT_LOG_LIMIT]
        client_log.warning("[client] %s %s", body.level, text)
        return Response(status_code=204)

    register_vod_routes(app, lock=lock, current_config=current_config, put_config=put_config)
    register_onboarding_routes(app, current_config=current_config, put_config=put_config)
    register_disk_routes(app, current_config=current_config)
    register_library_routes(app, lock=lock, current_config=current_config, put_config=put_config, serialize=_serialize)
    register_storage_routes(app, lock=lock, current_config=current_config, put_config=put_config)
    register_game_routes(app, lock=lock, current_config=current_config)
    register_category_routes(app, lock=lock, current_config=current_config)
    register_clip_cleanup_routes(app, lock=lock, current_config=current_config)
    register_telemetry_routes(app)
    register_share_routes(app, current_config=current_config, locate=lambda clip_id: _locate(app, clip_id))
    register_app_info_routes(app)
    register_admin_routes(app, current_config=current_config)
    register_update_routes(app)
    register_backfill_routes(app, current_config=current_config)

    cleanup_preview_registry.configure(lambda: (None, current_config()), lambda _, cfg: storage_budget.preview(cfg))
    cleanup_preview_registry.recompute_now()
    return app


def _serve_range(path: Path, request: Request, *, media_type: str) -> Response:
    """Range 헤더를 지원하는 파일 응답. (plan-ui.md §2.5 — <video> 탐색바에 필수)"""
    file_size = path.stat().st_size
    range_header = request.headers.get("range")

    if not range_header:
        data = path.read_bytes()
        return Response(
            content=data, media_type=media_type,
            headers={"accept-ranges": "bytes", "content-length": str(file_size)},
        )

    unit, _, range_spec = range_header.partition("=")
    start_s, _, end_s = range_spec.partition("-")
    start = int(start_s) if start_s else 0
    end = int(end_s) if end_s else file_size - 1
    end = min(end, file_size - 1)
    length = end - start + 1

    with open(path, "rb") as f:
        f.seek(start)
        chunk = f.read(length)

    return Response(
        content=chunk,
        status_code=206,
        media_type=media_type,
        headers={
            "accept-ranges": "bytes",
            "content-range": f"bytes {start}-{end}/{file_size}",
            "content-length": str(length),
        },
    )
