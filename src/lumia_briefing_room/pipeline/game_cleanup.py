"""자동 정리: 풀영상과 `자동 보관` 클립. (spec/pipeline.md §9 "자동 정리")

풀영상(`games/<경기키>/full.mp4`)은 지우고 `game.json`(결과·후보·마커·수정 기록)과 결과·초상화 이미지는 남긴다.
나이·개수 한도는 풀영상에만, 총 용량 한도는 풀영상 + `자동 보관` 클립(`retention.budgetVersion=2`) 합계에 적용한다.
용량 한도는 오래된 게임부터 그 게임의 풀영상 → 그 게임의 `자동 보관` 클립 순으로 지운다. 사용자가 보관한 클립은 대상이 아니다.
선정 규칙(한도, 고정·보호 태그)은 `retention.select_for_auto_clean` 을 쓴다.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lumia_briefing_room.config import RetentionConfig
from lumia_briefing_room.pipeline.auto_clips import AutoClip
from lumia_briefing_room.pipeline import game_candidates as gcand
from lumia_briefing_room.pipeline.delete_helper import PERMANENT, permanently_delete, send_to_recycle_bin
from lumia_briefing_room.pipeline.game_store import FULL_VIDEO, GAME_JSON
from lumia_briefing_room.pipeline.preserve_before_delete import candidates_to_preserve
from lumia_briefing_room.pipeline.retention import select_for_auto_clean

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class GameCleanupPlan:
    to_delete: list[Path]  # 풀영상을 지울(지운) 게임 폴더
    bytes_to_free: int
    preserve_clips: int = 0  # 지우기 전에 클립으로 남길(남긴) 후보 수 - `retention.preserveBeforeDelete` 가 켜졌을 때만
    held_back: list[Path] = field(default_factory=list)  # 클립을 못 남겨 이번엔 지우지 않은 폴더
    clips_to_delete: list[AutoClip] = field(default_factory=list)  # 지울(지운) `자동 보관` 클립


def _parse_utc(text) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


GamesDirs = Path | Sequence[Path]
VodDay = Callable[[str], str | None]  # 영상 id -> 영상 날짜(YYYY-MM-DD, 화면에 보이는 그 날짜)
ClipDeleter = Callable[[AutoClip], None]

FULL_RANK, CLIP_RANK = 1, 0


def _as_dirs(games_dirs: GamesDirs) -> list[Path]:
    return [games_dirs] if isinstance(games_dirs, Path) else list(games_dirs)


def _local_midnight_utc(day: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(day).astimezone(timezone.utc) if day else None
    except ValueError:
        return None


def _mtime(path: Path) -> datetime | None:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    except OSError:
        return None


@dataclass
class _Game:
    folder: Path
    data: dict
    created: datetime | None
    tiebreak: tuple
    tags: list[str]
    certain_clip_ids: set[str]


def _games(games_dirs: GamesDirs, vod_day: VodDay | None) -> list[_Game]:
    folders: list[Path] = []
    for games_dir in _as_dirs(games_dirs):
        try:
            folders += sorted(p for p in games_dir.iterdir() if p.is_dir())
        except OSError:
            continue
    games = []
    for folder in folders:
        try:
            data = json.loads((folder / GAME_JSON).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        created = _parse_utc(data.get("matchStartUtc"))
        tiebreak: tuple = ()
        if created is None and data.get("source") == "vod" and vod_day is not None:
            created = _local_midnight_utc(vod_day(str(data.get("vodId") or "")))
            tiebreak = (Path(str(data.get("vodFile") or "")).name.casefold(), int(data.get("vodGameIndex") or 0))
        created = created or _mtime(folder / FULL_VIDEO)
        tags: set[str] = set()
        certain: set[str] = set()
        for cand in gcand.all_candidates(data):
            tags.update(cand.get("tags") or [])
            user = cand.get("user") or {}
            if cand.get("certain") and not user.get("dismissed") and user.get("savedClipId"):
                certain.add(user["savedClipId"])
        games.append(_Game(folder, data, created, tiebreak, sorted(tags), certain))
    return games


def _entries(
    games_dirs: GamesDirs, vod_day: VodDay | None = None, auto_clips: Sequence[AutoClip] | None = None,
    *, preserve: bool = False,
) -> tuple[list[dict], list[dict]]:
    """(풀영상 항목, `자동 보관` 클립 항목). 클립은 자기 게임의 시각·보호를 따르고, 게임을 모르면 클립 정보의 경기 시각 또는 파일 시각."""
    games = _games(games_dirs, vod_day)
    full = []
    for game in games:
        video = game.folder / FULL_VIDEO
        try:
            size = video.stat().st_size
        except OSError:
            continue
        full.append(
            {
                "pinned": bool(game.data.get("pinned")),
                "tags": game.tags,
                "_created_at": game.created or _mtime(video),
                "_tiebreak": game.tiebreak,
                "_rank": FULL_RANK,
                "_size_bytes": size,
                "_path": game.folder,
                "_key": game.folder.name,
                "_source": "vod" if game.data.get("source") == "vod" else "steam",
                "_preserve": len(candidates_to_preserve(game.data)),
            }
        )
    by_folder = {game.folder: game for game in games}
    clips = []
    for clip in auto_clips or ():
        game = by_folder.get(clip.game_folder) if clip.game_folder is not None else None
        if game is not None and game.created is not None:
            entry = {
                "pinned": bool(game.data.get("pinned")),
                "tags": game.tags,
                "_created_at": game.created,
                "_tiebreak": game.tiebreak,
                "_key": game.folder.name,
                "_protected": preserve and clip.clip_id in game.certain_clip_ids,
            }
        else:
            created = _parse_utc(clip.meta.get("matchStartUtc")) or _mtime(clip.video)
            if created is None:
                continue
            entry = {"pinned": bool(clip.meta.get("pinned")), "tags": list(clip.meta.get("tags") or []), "_created_at": created, "_key": None}
        clips.append({**entry, "_rank": CLIP_RANK, "_size_bytes": clip.size_bytes, "_clip": clip})
    return full, clips


def _select(full: list[dict], clips: list[dict], cfg: RetentionConfig, now: datetime) -> list[dict]:
    if not clips:
        return select_for_auto_clean(full, cfg, now=lambda: now)
    by_age_or_count = select_for_auto_clean(full, dataclasses.replace(cfg, max_total_gb=None), now=lambda: now)
    chosen = {id(e) for e in by_age_or_count}
    rest = [e for e in full if id(e) not in chosen] + clips
    by_size = select_for_auto_clean(rest, dataclasses.replace(cfg, max_age_days=None, max_count=None), now=lambda: now)
    return by_age_or_count + by_size


def _counted_clips(cfg: RetentionConfig, auto_clips: Sequence[AutoClip] | None) -> Sequence[AutoClip] | None:
    """`budgetVersion` 이 1(이전 버전 규칙을 아직 확인하지 않음)이면 클립은 세지도 지우지도 않는다."""
    return auto_clips if cfg.budget_version >= 2 else None


def _selected(games_dir, cfg, now, vod_day, auto_clips) -> list[dict]:
    full, clips = _entries(games_dir, vod_day, _counted_clips(cfg, auto_clips), preserve=cfg.preserve_before_delete)
    return _select(full, clips, cfg, now)


def plan_game_cleanup(
    games_dir: GamesDirs, cfg: RetentionConfig, *, now: datetime | None = None, vod_day: VodDay | None = None,
    auto_clips: Sequence[AutoClip] | None = None,
) -> GameCleanupPlan:
    now = now or datetime.now(timezone.utc)
    if not cfg.auto_clean_enabled:
        return GameCleanupPlan([], 0)
    selected = _selected(games_dir, cfg, now, vod_day, auto_clips)
    folders = [e for e in selected if "_clip" not in e]
    preserve = sum(e["_preserve"] for e in folders) if cfg.preserve_before_delete else 0
    return GameCleanupPlan(
        [e["_path"] for e in folders], sum(e["_size_bytes"] for e in selected), preserve,
        clips_to_delete=[e["_clip"] for e in selected if "_clip" in e],
    )


def game_cleanup_preview(
    games_dir: GamesDirs, cfg: RetentionConfig, *, now: datetime | None = None, vod_day: VodDay | None = None,
    auto_clips: Sequence[AutoClip] | None = None,
) -> dict[str, dict]:
    """다음 자동 정리 때 지워질 것(경기 키 기준): 풀영상이면 이유·예정 시각, `autoClips` 는 그 게임의 지워질 `자동 보관` 클립 수.
    실제 정리와 같은 선정 함수를 쓴다. 게임을 모르는 클립은 여기 없고 `plan_game_cleanup` 의 합계에만 들어간다."""
    now = now or datetime.now(timezone.utc)
    if not cfg.auto_clean_enabled:
        return {}
    preview: dict[str, dict] = {}
    for e in _selected(games_dir, cfg, now, vod_day, auto_clips):
        if "_clip" in e:
            if e["_key"] is None:
                continue
            item = preview.setdefault(
                e["_key"], {"reason": e["_reason"], "dueAt": None, "preserveCount": 0, "fullVideo": False, "autoClips": 0}
            )
            item["autoClips"] += 1
            continue
        due_at = None
        if e["_reason"] == "age" and cfg.max_age_days is not None:
            due_at = (e["_created_at"] + timedelta(days=cfg.max_age_days)).isoformat().replace("+00:00", "Z")
        item = preview.setdefault(e["_key"], {"autoClips": 0})
        item.update(
            reason=e["_reason"], dueAt=due_at, fullVideo=True,
            preserveCount=e["_preserve"] if cfg.preserve_before_delete else 0,
        )
    return preview


def budget_usage(
    games_dir: GamesDirs, cfg: RetentionConfig, *, vod_day: VodDay | None = None, auto_clips: Sequence[AutoClip] | None = None,
) -> dict:
    """용량 한도에 세는 양. 정리와 같은 항목에서 센다(막대와 정리 합계가 어긋나지 않게)."""
    full, clips = _entries(games_dir, vod_day, _counted_clips(cfg, auto_clips))
    steam = sum(e["_size_bytes"] for e in full if e["_source"] == "steam")
    vod = sum(e["_size_bytes"] for e in full if e["_source"] == "vod")
    clip_bytes = sum(e["_size_bytes"] for e in clips)
    return {
        "steamBytes": steam,
        "vodBytes": vod,
        "fullVideoBytes": steam + vod,
        "autoClipBytes": clip_bytes,
        "autoClipCount": len(clips),
        "totalBytes": steam + vod + clip_bytes,
    }


def delete_full_video(folder: Path, *, mode: str) -> None:
    """풀영상 파일만 지우고 게임 기록에 지운 사실을 남긴다."""
    video = folder / FULL_VIDEO
    if mode == PERMANENT:
        permanently_delete([video])
    else:
        send_to_recycle_bin([video])
    path = folder / GAME_JSON
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    data["deletedFullVideo"] = data.get("fullVideo")
    data["fullVideo"] = None
    data["fullVideoDeletedAt"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def run_game_cleanup(
    games_dir: GamesDirs,
    cfg: RetentionConfig,
    *,
    now: datetime | None = None,
    preserve: Callable[[Path], bool] | None = None,
    vod_day: VodDay | None = None,
    auto_clips: Sequence[AutoClip] | None = None,
    delete_clip: ClipDeleter | None = None,
) -> GameCleanupPlan:
    """`preserve(폴더)` 는 지우기 직전 남길 클립을 저장하고 성공 여부를 돌려준다. 보존이 켜졌는데 `preserve` 가
    없거나 실패하면 그 풀영상은 지우지 않는다. `delete_clip` 이 없으면 클립은 지우지 않는다."""
    plan = plan_game_cleanup(games_dir, cfg, now=now, vod_day=vod_day, auto_clips=auto_clips)
    deleted: list[Path] = []
    held: list[Path] = []
    freed = 0
    for folder in plan.to_delete:
        if cfg.preserve_before_delete and not (preserve is not None and preserve(folder)):
            held.append(folder)
            continue
        try:
            size = (folder / FULL_VIDEO).stat().st_size
            delete_full_video(folder, mode=cfg.delete_mode)
        except OSError:
            log.exception("풀영상을 지우지 못했다: %s", folder)
            continue
        deleted.append(folder)
        freed += size
    deleted_clips: list[AutoClip] = []
    for clip in plan.clips_to_delete if delete_clip is not None else ():
        try:
            delete_clip(clip)
        except OSError:
            log.exception("자동 보관 클립을 지우지 못했다: %s", clip.video)
            continue
        deleted_clips.append(clip)
        freed += clip.size_bytes
    if deleted or held or deleted_clips:
        from lumia_briefing_room.pipeline.cleanup_registry import registry

        registry.notify_clips_changed()
    return GameCleanupPlan(deleted, freed, plan.preserve_clips, held, deleted_clips)
