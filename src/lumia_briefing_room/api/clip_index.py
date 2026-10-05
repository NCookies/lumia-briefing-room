"""클립 영상 경로 → 클립(정보가 있는 것 + 앱이 만들지 않은 것) 색인. 클립 정리·카테고리 API 가 같이 쓴다."""

from __future__ import annotations

import os
from pathlib import Path

from lumia_briefing_room.api.clips import ClipSummary, find_clip, scan_clips
from lumia_briefing_room.api.unknown_clips import summary_of as summary_of_unknown
from lumia_briefing_room.config import Config, discover_ffmpeg, resolve_paths
from lumia_briefing_room.pipeline.clip_files import content_fingerprint, find_unknown, unknown_videos, unlinked_videos
from lumia_briefing_room.pipeline.path_cache import cache


def norm(path: Path) -> str:
    return os.path.normcase(str(path))


def summaries_by_video(cfg: Config, only: set[str] | None = None) -> dict[str, ClipSummary]:
    """`only`(정규화한 영상 경로)가 있으면 앱 밖 영상은 그 안의 것만 조사한다(길이·썸네일 조사가 영상마다 오래 걸린다)."""
    resolved = resolve_paths(cfg.paths)
    libraries = (resolved.library_steam, resolved.library_vod)
    found: dict[str, ClipSummary] = {}
    for library in libraries:
        for clip in scan_clips(library, resolved.clip_roots):
            found[norm(clip.video)] = clip
    ffmpeg = discover_ffmpeg()
    for unknown in unknown_videos(libraries, resolved.clip_roots):
        if only is None or norm(unknown.path) in only:
            found[norm(unknown.path)] = summary_of_unknown(unknown, resolved.library_steam, ffmpeg)
    cache.flush()
    return found


def newest_clip_ids(cfg: Config, videos_by_folder: dict[str, list[Path]]) -> dict[str, str | None]:
    """폴더 이름 → 그 폴더에서 가장 최근 클립의 ID(없으면 None). 카테고리 대표 썸네일용.

    정보 없는 영상(앱 밖·정보를 잃은 것)은 지문 계산이 영상을 읽는 일이라 폴더마다 가장 최근 하나만 계산한다."""
    resolved = resolve_paths(cfg.paths)
    libraries = (resolved.library_steam, resolved.library_vod)
    known: dict[str, tuple[str, float]] = {}
    for library in libraries:
        for clip in scan_clips(library, resolved.clip_roots):
            known[norm(clip.video)] = (clip.id, clip.created_at.timestamp())
    unlinked = {norm(p) for p in unlinked_videos(libraries, resolved.clip_roots)}
    result: dict[str, str | None] = {}
    for name, videos in videos_by_folder.items():
        best: tuple[float, str | Path] | None = None
        for video in videos:
            key = norm(video)
            if key in known:
                clip_id, stamp = known[key]
                candidate: tuple[float, str | Path] | None = (stamp, clip_id)
            elif key in unlinked:
                try:
                    candidate = (video.stat().st_mtime, video)
                except OSError:
                    continue
            else:
                continue
            if best is None or candidate[0] > best[0]:
                best = candidate
        if best is None:
            result[name] = None
        elif isinstance(best[1], Path):
            try:
                result[name] = f"x_{content_fingerprint(best[1])}"
            except OSError:
                result[name] = None
        else:
            result[name] = best[1]
    cache.flush()
    return result


def locate_clip(cfg: Config, clip_id: str) -> ClipSummary | None:
    resolved = resolve_paths(cfg.paths)
    for library in (resolved.library_steam, resolved.library_vod):
        clip = find_clip(library, clip_id, resolved.clip_roots)
        if clip is not None:
            return clip
    unknown = find_unknown(clip_id, (resolved.library_steam, resolved.library_vod), resolved.clip_roots)
    if unknown is not None:
        return summary_of_unknown(unknown, resolved.library_steam, discover_ffmpeg())
    return None
