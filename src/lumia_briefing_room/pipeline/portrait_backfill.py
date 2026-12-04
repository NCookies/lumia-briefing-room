"""이미 저장된 게임의 초상화를 풀영상 앞부분(루트 선택 화면)에서 다시 자른다.

옛 규칙(세 칸이 처음 다 차는 프레임)으로 저장된 게임은 캐릭터 선택 도중 픽을 바꾸면 첫 픽이 남아 있다. 루트 선택에서 자른
게임(`portraitsSource="route_select"`)은 `force` 가 아니면 건너뛰고, 사용자가 고친 게임(`manual`)은 `force` 여도 건너뛴다.
새로 못 찾으면 옛 초상화를 그대로 둔다.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from lumia_briefing_room.detect.portrait import PORTRAIT_SOURCE_ROUTE_SELECT
from lumia_briefing_room.detect.types import PortraitCrops
from lumia_briefing_room.pipeline.clip_assets import resolve_character_portrait
from lumia_briefing_room.pipeline.game_backfill import clip_metas
from lumia_briefing_room.pipeline.game_files import list_games, update_game
from lumia_briefing_room.pipeline.game_store import FULL_VIDEO
from lumia_briefing_room.pipeline.portrait_edit import is_locked
from lumia_briefing_room.pipeline.portrait_scan import PORTRAIT_SLOTS, save_portrait_image

log = logging.getLogger(__name__)


@dataclass
class PortraitBackfillReport:
    filled: int = 0
    skipped: int = 0
    no_video: int = 0
    not_found: int = 0
    failed: int = 0
    clips: int = 0


def needs_portraits(game: dict) -> bool:
    return game.get("portraitsSource") != PORTRAIT_SOURCE_ROUTE_SELECT and not is_locked(game)


def backfill_game_portraits(
    games_dir: Path,
    clips_dir: Path | None,
    *,
    find: Callable[[Path], PortraitCrops | None],
    keys: Iterable[str] | None = None,
    force: bool = False,
    on_game: Callable[[str, str], None] | None = None,
) -> PortraitBackfillReport:
    """스팀 게임은 그 게임 클립이 쓰는 초상화 사본(`.thumbs`)도 같은 그림으로 바꾼다(영상 파일 게임의 클립은 그대로)."""
    report = PortraitBackfillReport()
    wanted = set(keys) if keys is not None else None

    def note(key: str, text: str) -> None:
        if on_game is not None:
            on_game(key, text)

    for game in list_games(games_dir):
        key = game["gameKey"]
        if wanted is not None and key not in wanted:
            continue
        if game.get("gameMode") == "cobalt" or is_locked(game) or (not force and not needs_portraits(game)):
            report.skipped += 1
            continue
        folder = games_dir / key
        video = folder / FULL_VIDEO
        if not video.is_file():
            report.no_video += 1
            note(key, "풀영상이 없어 건너뜀")
            continue
        try:
            found = find(video)
        except Exception:
            log.exception("게임 %s 초상화 판독 실패", key)
            report.failed += 1
            note(key, "판독 실패")
            continue
        if found is None:
            report.not_found += 1
            note(key, "선택 화면을 못 찾아 옛 초상화를 둠")
            continue

        names = {}
        for slot in PORTRAIT_SLOTS:
            save_portrait_image(getattr(found, slot), folder / f"portrait_{slot}.jpg")
            names[slot] = f"portrait_{slot}.jpg"

        def change(data: dict) -> None:
            data["portraits"] = names
            data["portraitsSource"] = found.source

        update_game(games_dir, key, change)

        if clips_dir is not None and game.get("source", "steam") == "steam":
            report.clips += _replace_clip_copies(clips_dir, game, found)
        report.filled += 1
        note(key, f"초상화를 다시 자름({found.source})")
    return report


def _replace_clip_copies(clips_dir: Path, game: dict, found: PortraitCrops) -> int:
    targets: set[tuple[Path, str]] = set()
    for meta_path, meta in clip_metas(clips_dir, game):
        for slot in PORTRAIT_SLOTS:
            path = resolve_character_portrait(meta_path, meta, slot)
            if path is not None and path.is_file() and (path, slot) not in targets:
                save_portrait_image(getattr(found, slot), path)
                targets.add((path, slot))
    return len({path for path, _ in targets})
