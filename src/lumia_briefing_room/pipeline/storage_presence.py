"""저장 폴더(풀영상·클립 영상)가 있는 드라이브가 빠져 있는지.

외장 드라이브를 뽑으면 게임 폴더와 클립 영상이 통째로 안 보이지만 클립 정보(library)는 앱 데이터에 그대로 있다.
이 상태를 "게임이 지워졌다"로 읽으면 자동 정리·이전 버전 게임 통합이 엉뚱하게 돈다. 그래서 폴더가 아니라 드라이브(앵커)를 본다 —
드라이브는 있는데 폴더만 없으면 아직 만들지 않은(새로 설치한) 것이라 정상이다.
"""

from __future__ import annotations

from pathlib import Path

from lumia_briefing_room.config import PathsConfig, resolve_paths, uses_legacy_layout


def _storage_folders(cfg: PathsConfig) -> list[Path]:
    resolved = resolve_paths(cfg)
    if uses_legacy_layout(cfg):
        return [resolved.games_steam, resolved.clips_steam, resolved.clips_vod]
    return [resolved.games_steam.parent, resolved.clips_root]


def missing_storage(cfg: PathsConfig) -> Path | None:
    """드라이브가 없는 첫 저장 폴더(풀영상 폴더가 먼저). 모두 있으면 None."""
    for folder in _storage_folders(cfg):
        anchor = folder.anchor
        if anchor and not Path(anchor).exists():
            return folder
    return None
