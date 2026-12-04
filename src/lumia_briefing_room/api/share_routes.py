"""클립 공유 API. 공유는 스팀 녹화로 만든 클립만(영상 파일 탭 클립은 남의 방송, 앱 밖 영상은 출처를 모른다).

`GET /api/share/status` 는 공유 스위치가 꺼져 있으면 네트워크를 쓰지 않는다(`share/manager.py`).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException

from lumia_briefing_room.config import Config, resolve_paths
from lumia_briefing_room.share.client import ShareFailure
from lumia_briefing_room.share.manager import ShareManager


def share_eligibility(found, library_steam: Path) -> str | None:
    """공유할 수 없으면 그 이유(화면 문구), 할 수 있으면 None."""
    if found is None:
        return "클립을 찾을 수 없습니다"
    root, clip = found
    if clip.meta.get("unknownVideo"):
        return "앱이 만들지 않은 영상은 공유할 수 없습니다"
    if root != library_steam or clip.id.startswith("vod_"):
        return "스팀 녹화로 만든 클립만 공유할 수 있습니다"
    return None


def register_share_routes(app: FastAPI, *, current_config: Callable[[], Config], locate: Callable[[str], object]) -> None:
    def manager() -> ShareManager:
        if getattr(app.state, "share_manager", None) is None:
            app.state.share_manager = ShareManager(config_path=app.state.config_path)
        return app.state.share_manager

    def failure(exc: ShareFailure, status: int = 502) -> HTTPException:
        return HTTPException(status, exc.message)

    @app.get("/api/share/status")
    def share_status():
        return manager().status()

    @app.get("/api/share/clips/{clip_id}")
    def share_clip(clip_id: str):
        found = locate(clip_id)
        reason = share_eligibility(found, resolve_paths(current_config().paths).library_steam)
        duration = float(found[1].meta.get("durationSec") or 0) if found else 0.0
        return {"eligible": reason is None, "reason": reason, "durationSec": duration,
                "link": manager().link_for_clip(clip_id)}

    @app.post("/api/share/clips/{clip_id}")
    def share_start(clip_id: str, body: dict):
        found = locate(clip_id)
        reason = share_eligibility(found, resolve_paths(current_config().paths).library_steam)
        if reason:
            raise HTTPException(404 if found is None else 400, reason)
        _, clip = found
        lifetime = body.get("lifetimeDays")
        if not isinstance(lifetime, int):
            raise HTTPException(400, "보관 기간은 30일 또는 90일입니다")
        try:
            job_id = manager().start(
                clip_id=clip_id, clip_uid=clip.meta.get("clipUid"), source=clip.video,
                duration_sec=float(clip.meta.get("durationSec") or 0), lifetime_days=lifetime,
            )
        except ShareFailure as exc:
            raise failure(exc, 400)
        return {"jobId": job_id}

    @app.get("/api/share/jobs/{job_id}")
    def share_job(job_id: str):
        job = manager().job(job_id)
        if job is None:
            raise HTTPException(404, "공유 작업을 찾을 수 없습니다")
        return job

    @app.get("/api/share/links")
    def share_links():
        return manager().list_links()

    @app.delete("/api/share/links/{share_id}")
    def share_delete(share_id: str):
        try:
            return {"deleted": manager().delete(share_id)}
        except ShareFailure as exc:
            raise failure(exc)
