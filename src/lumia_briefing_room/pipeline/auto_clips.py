"""자동 정리가 세고 지우는 `자동 보관` 클립. (spec/pipeline.md §9 "자동 정리")

`자동 보관` 카테고리(`clips\\자동 보관` 아래, 하위 폴더 포함)의 영상만 다룬다. `보관함`·사용자 카테고리는 사용자가 보관한 것이라
여기 들어오지 않고, 카테고리가 없는 옛 경로 모드는 구분할 수 없어 아무것도 돌려주지 않는다(`categories.is_user_archived`).
클립이 어느 게임의 후보로 만들어졌는지는 `game.json` 후보의 `user.savedClipId` 로 잇는다.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from lumia_briefing_room.config import AUTO_ARCHIVE_FOLDER, Config, resolve_paths
from lumia_briefing_room.pipeline import categories
from lumia_briefing_room.pipeline import game_candidates as gcand
from lumia_briefing_room.pipeline.clip_files import link_all, load_metas
from lumia_briefing_room.pipeline.delete_helper import PERMANENT, delete_clip, permanently_delete, send_to_recycle_bin
from lumia_briefing_room.pipeline.game_files import GameNotFound, update_game
from lumia_briefing_room.pipeline.game_records import records_dir_for
from lumia_briefing_room.pipeline.game_store import GAME_JSON
from lumia_briefing_room.pipeline.label_archive import archive_dir_for
from lumia_briefing_room.pipeline.proxy import proxy_file

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class AutoClip:
    video: Path
    size_bytes: int
    clip_id: str | None = None  # None = 정보(json)와 이어지지 않는 영상
    library: Path | None = None
    meta: dict = field(default_factory=dict, compare=False)
    game_folder: Path | None = None  # 이 클립을 만든 게임 폴더
    candidate_id: str | None = None
    category: str | None = None
    game: dict = field(default_factory=dict, compare=False)
    shared: bool = False  # 같은 정보(json)를 쓰는 복사본 영상이 더 있다

    @property
    def meta_path(self) -> Path | None:
        return self.library / f"{self.clip_id}.json" if self.library is not None and self.clip_id else None


def _owners(games_dirs: Sequence[Path], libraries: dict[str, Path]) -> dict[tuple[Path, str], tuple[Path, str, dict]]:
    """(정보 폴더, 클립 ID) → (게임 폴더, 후보 ID, 게임 기록)."""
    found: dict[tuple[Path, str], tuple[Path, str, dict]] = {}
    for games_dir in games_dirs:
        try:
            folders = [p for p in games_dir.iterdir() if p.is_dir()]
        except OSError:
            continue
        for folder in folders:
            try:
                game = json.loads((folder / GAME_JSON).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(game, dict):
                continue
            library = libraries["vod" if game.get("source") == "vod" else "steam"]
            for cand in gcand.all_candidates(game):
                clip_id = (cand.get("user") or {}).get("savedClipId")
                if clip_id:
                    found.setdefault((library, clip_id), (folder, cand.get("id"), game))
    return found


def _size(path: Path) -> int | None:
    try:
        return path.stat().st_size
    except OSError:
        return None


@dataclass(frozen=True)
class ClipScan:
    """클립 정보 폴더 두 개와 클립 영상 자리를 한 번 이은 결과(요청 하나에 한 번만 — 영상 폴더 전체를 훑는다)."""

    metas: dict[Path, dict[str, dict]]
    primary: dict[tuple[Path, str], Path]
    extras: list[tuple[Path, str, str, Path]]
    unlinked: list[Path]
    owners: dict[tuple[Path, str], tuple[Path, str, dict]]


def scan(cfg: Config) -> ClipScan:
    resolved = resolve_paths(cfg.paths)
    libraries = {"steam": resolved.library_steam, "vod": resolved.library_vod}
    metas = {lib: dict(load_metas(lib)) for lib in dict.fromkeys(libraries.values())}
    linked = link_all([(lib, list(items.items())) for lib, items in metas.items()], resolved.clip_roots)
    return ClipScan(metas, linked.primary, linked.extras, linked.unlinked, _owners(resolved.games_dirs, libraries))


def category_clips(cfg: Config, found: ClipScan, wanted: Callable[[str], bool] = lambda name: True) -> list[AutoClip]:
    """카테고리(`clips` 바로 아래 폴더, 하위 폴더 포함) 안의 클립 영상. `clips` 바로 밑의 영상은 어느 카테고리에도 없어 빠진다."""
    shared = {(meta_dir, base) for meta_dir, _, base, _ in found.extras}
    clips: list[AutoClip] = []
    for (library, clip_id), video in found.primary.items():
        name = categories.category_of(cfg, video)
        size = _size(video) if name is not None and wanted(name) else None
        if size is None:
            continue
        folder, cand_id, game = found.owners.get((library, clip_id), (None, None, {}))
        clips.append(AutoClip(
            video, size, clip_id, library, found.metas[library].get(clip_id) or {}, folder, cand_id,
            category=name, game=game, shared=(library, clip_id) in shared,
        ))
    for video in [*found.unlinked, *(p for *_, p in found.extras)]:
        name = categories.category_of(cfg, video)
        size = _size(video) if name is not None and wanted(name) else None
        if size is not None:
            clips.append(AutoClip(video, size, category=name))
    return sorted(clips, key=lambda c: str(c.video))


def find_auto_clips(cfg: Config) -> list[AutoClip]:
    if not categories.enabled(cfg):
        return []
    if not (resolve_paths(cfg.paths).clips_root / AUTO_ARCHIVE_FOLDER).is_dir():
        return []
    return category_clips(cfg, scan(cfg), lambda name: name == AUTO_ARCHIVE_FOLDER)


def forget_saved_clip(game_folder: Path | None, candidate_id: str | None, clip_id: str | None) -> None:
    """지운 클립의 저장됨 표시만 뗀다. 후보는 남아 풀영상이 있으면 다시 보관할 수 있다(게임 행 `자동 보관 클립 삭제` 와 같다)."""
    if game_folder is None or candidate_id is None:
        return

    def change(data: dict) -> None:
        cand = gcand.find_candidate(data, candidate_id)
        user = (cand or {}).get("user") or {}
        if cand is None or user.get("savedClipId") != clip_id:
            return
        for key in ("savedClipId", "savedStart", "savedEnd"):
            user.pop(key, None)
        cand["user"] = user

    try:
        update_game(game_folder.parent, game_folder.name, change)
    except GameNotFound:
        pass


def make_auto_clip_deleter(cfg: Config, mode: str | None = None) -> Callable[[AutoClip], None]:
    """클립 탭 삭제와 같은 처리(라벨 보관·게임 기록·재생용 변환 영상)로 지운다. 방식은 `mode`, 없으면 `retention.deleteMode`.
    복사본 영상이 더 있는 클립은 클립 탭처럼 영상만 지우고 정보는 남긴다."""
    resolved = resolve_paths(cfg.paths)
    mode = mode or cfg.retention.delete_mode

    def delete(clip: AutoClip) -> None:
        proxy = proxy_file(resolved.proxy_cache, clip.clip_id) if clip.clip_id else None
        proxy = proxy if proxy is not None and proxy.exists() else None
        meta_path = clip.meta_path
        if meta_path is None or not meta_path.exists() or clip.shared:
            files = [f for f in (clip.video, proxy) if f is not None and f.exists()]
            (permanently_delete if mode == PERMANENT else send_to_recycle_bin)(files)
            if clip.shared:
                return
        else:
            keep_records = cfg.retention.keep_game_records and clip.library == resolved.library_steam
            delete_clip(
                meta_path, mode=mode, archive_dir=archive_dir_for(clip.library),
                records_dir=records_dir_for(clip.library) if keep_records else None, proxy=proxy, video=clip.video,
            )
        forget_saved_clip(clip.game_folder, clip.candidate_id, clip.clip_id)

    return delete
