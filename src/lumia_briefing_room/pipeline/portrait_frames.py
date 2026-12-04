"""초상화 고치기: 풀영상 앞부분(선택 화면)에서 사용자가 고를 장면 후보를 찾고, 고른 장면에서 초상화를 다시 자른다.

자동 판독(`detect/portrait.py`)은 루트 선택의 마지막 프레임 하나만 쓰지만, 그 장면이 틀렸을 때 사용자가 다른 장면을 고를 수 있게
선택 화면으로 읽히는 키프레임을 고르게 추려 보여 준다. 선택 화면을 하나도 못 읽으면(오버레이·다른 해상도) 앞부분 키프레임을 그대로
보여 준다 - 판독이 틀린 게임일수록 판독이 못 읽는 화면일 수 있어서다.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

import numpy as np

from lumia_briefing_room.detect.portrait import PORTRAIT_SOURCE_ROUTE_SELECT, crop_portraits, select_screen_page
from lumia_briefing_room.detect.types import PortraitCrops
from lumia_briefing_room.pipeline.portrait_scan import PORTRAIT_BACK_SCAN_SEC, PORTRAIT_SCAN_SEC
from lumia_briefing_room.profiles.models import ResolutionProfile
from lumia_briefing_room.video.vod import VodFileSource, find_ffprobe

FRAME_LIMIT = 12
SCAN_SEC = PORTRAIT_BACK_SCAN_SEC + PORTRAIT_SCAN_SEC
_SEEK_MARGIN_SEC = 0.05
_SEEK_WINDOW_SEC = 1.0

T = TypeVar("T")


@dataclass
class PortraitFrame:
    t: float
    page: str | None
    crops: PortraitCrops


def thin(items: list[T], limit: int, *, keep: Callable[[T], bool] | None = None) -> list[T]:
    """처음과 끝을 포함해 고르게 `limit` 개로 줄인다. `keep` 이 참인 항목(마지막 하나)은 가장 가까운 자리를 대신해 남긴다."""
    if len(items) <= limit:
        return list(items)
    step = (len(items) - 1) / (limit - 1)
    indices = sorted({round(i * step) for i in range(limit)})
    if keep is not None:
        wanted = [i for i, item in enumerate(items) if keep(item)]
        if wanted and wanted[-1] not in indices:
            nearest = min(range(len(indices)), key=lambda j: abs(indices[j] - wanted[-1]))
            indices[nearest] = wanted[-1]
            indices.sort()
    return [items[i] for i in indices]


def pick_frames(
    frames: Iterable[tuple[float, np.ndarray]],
    *,
    classify: Callable[[np.ndarray], str | None],
    crop: Callable[[np.ndarray], PortraitCrops],
    limit: int = FRAME_LIMIT,
) -> list[PortraitFrame]:
    found: list[PortraitFrame] = []
    every: list[PortraitFrame] = []
    for t, frame in frames:
        page = classify(frame)
        entry = PortraitFrame(t=float(t), page=page, crops=crop(frame))
        if page is not None:
            found.append(entry)
        elif not found:
            every.append(entry)
    if found:
        return thin(found, limit, keep=lambda f: f.page == PORTRAIT_SOURCE_ROUTE_SELECT)
    return thin(every, limit)


def _source(video: Path, start: float, end: float, ffmpeg_path: Path, hwaccel: str | None) -> VodFileSource:
    return VodFileSource(
        video, ffmpeg_path=ffmpeg_path, ffprobe_path=find_ffprobe(ffmpeg_path), start_sec=start, end_sec=end, hwaccel=hwaccel,
    )


def scan_full_video(video: Path, *, ffmpeg_path: Path, hwaccel: str | None = None) -> list[PortraitFrame]:
    """풀영상 앞부분(자동 판독과 같은 길이)의 키프레임에서 장면 후보를 고른다."""
    source = _source(video, 0.0, SCAN_SEC, ffmpeg_path, hwaccel)
    profile = ResolutionProfile.for_resolution(source.width, source.height)
    frames = source.frames()
    try:
        return pick_frames(frames, classify=lambda f: select_screen_page(f, profile), crop=lambda f: crop_portraits(f, profile))
    finally:
        frames.close()


def crops_at(video: Path, t: float, *, ffmpeg_path: Path, hwaccel: str | None = None) -> PortraitCrops | None:
    """`t` 초(장면 후보의 키프레임 시각) 장면에서 초상화 세 장을 자른다. 영상이 그보다 짧으면 None."""
    source = _source(video, max(0.0, t - _SEEK_MARGIN_SEC), t + _SEEK_WINDOW_SEC, ffmpeg_path, hwaccel)
    profile = ResolutionProfile.for_resolution(source.width, source.height)
    frames = source.frames()
    best: tuple[float, np.ndarray] | None = None
    try:
        for ft, frame in frames:
            if best is None or abs(ft - t) < abs(best[0] - t):
                best = (ft, frame)
    finally:
        frames.close()
    return crop_portraits(best[1], profile) if best is not None else None
