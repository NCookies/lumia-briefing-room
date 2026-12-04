"""초상화 고치기 API: 풀영상의 선택 화면 장면 후보, 그 장면의 초상화 그림, 고친 초상화 저장(잠금). (plan §2-6)"""

from __future__ import annotations

import io
import threading
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import Response
from PIL import Image

from lumia_briefing_room.detect.types import PortraitCrops
from lumia_briefing_room.pipeline.game_files import game_dir, update_game
from lumia_briefing_room.pipeline.game_store import FULL_VIDEO
from lumia_briefing_room.pipeline.portrait_edit import PortraitEditError, lock_portraits, parse_portrait_edit, sync_clip_portraits
from lumia_briefing_room.pipeline.portrait_frames import PortraitFrame, crops_at, scan_full_video
from lumia_briefing_room.pipeline.portrait_scan import PORTRAIT_SLOTS

_CACHED_GAMES = 2


class _FrameCache:
    """게임마다 마지막으로 찾은 장면 후보의 초상화 그림(풀영상이 바뀌면 버린다). 대화상자를 연 게임 몇 개만 기억한다."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._games: OrderedDict[str, tuple[int, dict[float, PortraitCrops]]] = OrderedDict()

    def put(self, key: str, stamp: int, frames: list[PortraitFrame]) -> None:
        with self._lock:
            self._games[key] = (stamp, {round(f.t, 3): f.crops for f in frames})
            self._games.move_to_end(key)
            while len(self._games) > _CACHED_GAMES:
                self._games.popitem(last=False)

    def get(self, key: str, stamp: int, t: float) -> PortraitCrops | None:
        with self._lock:
            entry = self._games.get(key)
            if entry is None or entry[0] != stamp:
                return None
            return entry[1].get(round(t, 3))


def _jpeg(image) -> bytes:
    out = io.BytesIO()
    Image.fromarray(image).save(out, format="JPEG", quality=90)
    return out.getvalue()


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def register_portrait_routes(
    app: FastAPI,
    *,
    games_dir: Callable[[str], Path],
    load_or_404: Callable[[str], dict],
    with_portraits: Callable[[dict, Path], dict],
    clip_paths: Callable[[dict], list[Path]],
    summary: Callable[[dict], dict],
    ffmpeg: Callable[[], Path],
    hwaccel: Callable[[], str | None],
) -> None:
    cache = _FrameCache()

    def portrait_game(key: str) -> dict:
        game = load_or_404(key)
        if game.get("gameMode") == "cobalt":
            raise HTTPException(400, "코발트 프로토콜 게임은 초상화를 쓰지 않습니다")
        return game

    def full_video(key: str) -> tuple[Path, int]:
        path = game_dir(games_dir(key), key) / FULL_VIDEO
        try:
            return path, path.stat().st_mtime_ns
        except OSError:
            raise HTTPException(409, "풀영상이 없어 다른 장면에서 다시 고를 수 없습니다. 틀린 초상화를 비우는 것만 할 수 있습니다")

    def crops_for(key: str, video: Path, stamp: int, t: float) -> PortraitCrops:
        crops = cache.get(key, stamp, t)
        if crops is None:
            try:
                crops = crops_at(video, t, ffmpeg_path=ffmpeg(), hwaccel=hwaccel())
            except RuntimeError:
                crops = None
        if crops is None:
            raise HTTPException(400, "그 장면을 풀영상에서 읽지 못했습니다")
        return crops

    @app.get("/api/games/{key}/portrait-frames")
    def portrait_frames(key: str):
        portrait_game(key)
        video, stamp = full_video(key)
        try:
            frames = scan_full_video(video, ffmpeg_path=ffmpeg(), hwaccel=hwaccel())
        except RuntimeError as exc:
            raise HTTPException(500, f"풀영상을 읽지 못했습니다: {exc}")
        cache.put(key, stamp, frames)
        return {"frames": [{"t": round(f.t, 3), "page": f.page} for f in frames]}

    @app.get("/api/games/{key}/portrait-frames/{slot}")
    def portrait_frame_image(key: str, slot: str, t: float):
        if slot not in PORTRAIT_SLOTS:
            raise HTTPException(404, "잘못된 초상화 자리입니다")
        portrait_game(key)
        video, stamp = full_video(key)
        return Response(_jpeg(getattr(crops_for(key, video, stamp, t), slot)), media_type="image/jpeg")

    @app.post("/api/games/{key}/portraits")
    def edit_portraits(key: str, body: dict = Body(...)):
        game = portrait_game(key)
        try:
            edit = parse_portrait_edit(body)
        except PortraitEditError as exc:
            raise HTTPException(400, str(exc))
        changes = {}
        times = {slot: t for slot, t in edit.items() if t is not None}
        if times:
            video, stamp = full_video(key)
            for slot, t in times.items():
                changes[slot] = getattr(crops_for(key, video, stamp, t), slot)
        changes.update({slot: None for slot, t in edit.items() if t is None})

        folder = game_dir(games_dir(key), key)
        fields = lock_portraits(folder, with_portraits(game, folder), changes, edited_at=_now())
        updated = update_game(games_dir(key), key, lambda data: data.update(fields))
        sync_clip_portraits(clip_paths(updated), folder, updated)
        return summary(updated)
