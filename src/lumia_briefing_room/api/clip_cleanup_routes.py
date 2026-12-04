"""클립 일괄 정리 API (spec/ui.md "클립 일괄 정리"). 요청마다 클립 찾기는 한 번(`auto_clips.scan`)."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI, HTTPException

from lumia_briefing_room.config import Config
from lumia_briefing_room.pipeline import categories as cats
from lumia_briefing_room.pipeline import clip_cleanup
from lumia_briefing_room.pipeline.auto_clips import scan
from lumia_briefing_room.pipeline.cleanup_registry import registry as cleanup_preview_registry
from lumia_briefing_room.pipeline.delete_helper import PERMANENT, RECYCLE


def _mode(cfg: Config, body: dict) -> str:
    """확인 창에서 고른 방식(`mode`). 없으면 설정한 삭제 방식 — 설정 저장과 삭제 요청이 엇갈려 옛 방식으로 지우지 않게 요청에 같이 싣는다."""
    mode = body.get("mode") or cfg.ui.delete_mode
    if mode not in (RECYCLE, PERMANENT):
        raise HTTPException(400, "mode 는 recycle 또는 permanent 여야 합니다")
    return mode


def register_clip_cleanup_routes(app: FastAPI, *, lock, current_config: Callable[[], Config]) -> None:
    @app.post("/api/clip-cleanup/preview")
    def preview(body: dict | None = None):
        cfg = current_config()
        if not cats.enabled(cfg):
            return {"enabled": False}
        try:
            criteria = clip_cleanup.Criteria.from_body(body or {})
        except ValueError as exc:
            raise HTTPException(400, str(exc))
        with lock:
            return clip_cleanup.preview(cfg, scan(cfg), criteria)

    @app.post("/api/clip-cleanup/delete")
    def delete(body: dict):
        items = [str(i) for i in body.get("items") or []]
        if not items:
            raise HTTPException(400, "지울 클립을 골라야 합니다")
        cfg = current_config()
        if not cats.enabled(cfg):
            raise HTTPException(409, "이전 버전 폴더 구조에서는 일괄 정리를 쓸 수 없습니다")
        mode = _mode(cfg, body)
        with lock:
            result = clip_cleanup.delete(cfg, scan(cfg), items, mode)
        cleanup_preview_registry.notify_clips_changed()
        return result

    @app.get("/api/clip-cleanup/orphans")
    def orphans():
        cfg = current_config()
        if not cats.enabled(cfg):
            return {"enabled": False, "reachable": False, "orphans": []}
        with lock:
            if not clip_cleanup.reachable(cfg):
                return {"enabled": True, "reachable": False, "orphans": []}
            found = scan(cfg)
            listed = [clip_cleanup.describe_orphan(cfg, found, o) for o in clip_cleanup.find_orphans(cfg, found)]
        return {"enabled": True, "reachable": True, "orphans": listed}

    @app.post("/api/clip-cleanup/orphans/delete")
    def delete_orphans(body: dict):
        keys = [str(k) for k in body.get("keys") or []]
        if not keys:
            raise HTTPException(400, "지울 정보를 골라야 합니다")
        cfg = current_config()
        if not cats.enabled(cfg):
            raise HTTPException(409, "이전 버전 폴더 구조에서는 일괄 정리를 쓸 수 없습니다")
        mode = _mode(cfg, body)
        with lock:
            if not clip_cleanup.reachable(cfg):
                raise HTTPException(409, "클립 폴더를 찾을 수 없어 지우지 않았습니다. 드라이브가 연결돼 있는지 확인해 주세요")
            result = clip_cleanup.delete_orphans(cfg, scan(cfg), keys, mode)
        cleanup_preview_registry.notify_clips_changed()
        return result
