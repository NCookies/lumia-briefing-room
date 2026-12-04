"""클립 일괄 정리: 모든 카테고리에서 조건(카테고리·기간·게임)으로 클립을 고르고, 영상이 없어진 클립 정보를 찾는다. (spec/ui.md "클립 일괄 정리")

클립 찾기는 요청마다 `auto_clips.scan` 한 번(영상 폴더 전체를 훑는 일이라 클립·게임마다 되풀이하지 않는다).
지우기는 자동 정리와 같은 `make_auto_clip_deleter` → `delete_helper.delete_clip` 이다(라벨 보관·게임 기록·썸네일·재생용 변환 영상).
"""

from __future__ import annotations

import functools
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from lumia_briefing_room.config import AUTO_ARCHIVE_FOLDER, Config, resolve_paths
from lumia_briefing_room.pipeline import categories
from lumia_briefing_room.pipeline.auto_clips import AutoClip, ClipScan, category_clips, forget_saved_clip, make_auto_clip_deleter
from lumia_briefing_room.pipeline.clip_assets import resolve_thumbnail
from lumia_briefing_room.pipeline.delete_helper import delete_clip
from lumia_briefing_room.pipeline.game_cleanup import _local_midnight_utc, _mtime, _parse_utc
from lumia_briefing_room.pipeline.game_records import records_dir_for
from lumia_briefing_room.pipeline.label_archive import archive_dir_for
from lumia_briefing_room.pipeline.proxy import proxy_file
from lumia_briefing_room.pipeline.vod_dates import make_vod_day_lookup


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Criteria:
    """`None` 은 그 조건으로 거르지 않는다는 뜻. 날짜는 이 PC 의 날짜(로컬)로 비교한다."""

    categories: frozenset[str] | None = None
    older_than_days: int | None = None
    date_from: date | None = None
    date_to: date | None = None
    game_keys: frozenset[str] | None = None

    @classmethod
    def from_body(cls, body: dict) -> Criteria:
        def names(key: str) -> frozenset[str] | None:
            value = body.get(key)
            if value is None:
                return None
            if not isinstance(value, list):
                raise ValueError(f"{key} 는 목록이어야 합니다")
            return frozenset(str(v) for v in value)

        def day(key: str) -> date | None:
            value = body.get(key)
            if value in (None, ""):
                return None
            try:
                return date.fromisoformat(str(value))
            except ValueError:
                raise ValueError(f"{key} 는 YYYY-MM-DD 날짜여야 합니다") from None

        days = body.get("olderThanDays")
        if days is not None and (isinstance(days, bool) or not isinstance(days, int) or days < 0):
            raise ValueError("olderThanDays 는 0 이상의 정수여야 합니다")
        return cls(names("categories"), days, day("dateFrom"), day("dateTo"), names("gameKeys"))


@dataclass(frozen=True)
class Entry:
    clip: AutoClip
    rel: str
    when: datetime | None

    @property
    def game_key(self) -> str | None:
        return self.clip.game_folder.name if self.clip.game_folder is not None else None

    @property
    def pinned(self) -> bool:
        return bool(self.clip.game.get("pinned")) or bool(self.clip.meta.get("pinned"))

    @property
    def user_archived(self) -> bool:
        return self.clip.category != AUTO_ARCHIVE_FOLDER


def _rel(cfg: Config, video: Path) -> str:
    return video.relative_to(categories.clips_root(cfg)).as_posix()


def _clip_time(clip: AutoClip, vod_day: Callable[[str], str | None]) -> datetime | None:
    """경기 시각(클립 정보 → 클립을 만든 게임 기록 → 영상 파일 게임은 목록에 보이는 영상 날짜), 모르면 영상 파일 수정 시각."""
    when = _parse_utc(clip.meta.get("matchStartUtc")) or _parse_utc(clip.game.get("matchStartUtc"))
    if when is None and clip.game.get("source") == "vod":
        when = _local_midnight_utc(vod_day(str(clip.game.get("vodId") or "")))
    return when or _mtime(clip.video)


def entries(cfg: Config, found: ClipScan) -> list[Entry]:
    vod_day = functools.lru_cache(maxsize=None)(make_vod_day_lookup(cfg))
    return [Entry(c, _rel(cfg, c.video), _clip_time(c, vod_day)) for c in category_clips(cfg, found)]


def is_protected(cfg: Config, entry: Entry) -> bool:
    """자동 정리와 같은 고정 보호(`retention.protectPinned`): 고정한 게임(또는 옛 클립의 고정)의 클립은 일괄 정리가 지우지 않는다."""
    return cfg.retention.protect_pinned and entry.pinned


def matches(entry: Entry, criteria: Criteria, now: datetime) -> bool:
    if criteria.categories is not None and entry.clip.category not in criteria.categories:
        return False
    if criteria.game_keys is not None and entry.game_key not in criteria.game_keys:
        return False
    if criteria.older_than_days is not None or criteria.date_from or criteria.date_to:
        if entry.when is None:
            return False
        if criteria.older_than_days is not None and entry.when > now - timedelta(days=criteria.older_than_days):
            return False
        local_day = entry.when.astimezone().date()
        if criteria.date_from and local_day < criteria.date_from:
            return False
        if criteria.date_to and local_day > criteria.date_to:
            return False
    return True


def _stamp(when: datetime | None) -> str | None:
    return when.astimezone(timezone.utc).isoformat().replace("+00:00", "Z") if when else None


def _game_label(game: dict) -> str:
    if game.get("title"):
        return str(game["title"])
    if game.get("source") == "vod":
        return f"{Path(str(game.get('vodFile') or '')).name} {int(game.get('vodGameIndex') or 0)}번째 게임".strip()
    return "스팀 녹화"


def _tally(items: Iterable[Entry]) -> dict:
    items = list(items)
    return {"count": len(items), "bytes": sum(e.clip.size_bytes for e in items)}


def preview(cfg: Config, found: ClipScan, criteria: Criteria) -> dict:
    """조건에 맞는 클립(고정 보호로 빠지는 것은 `protected` 로만 센다)과 고르기용 카테고리·게임 목록(조건과 무관한 전체)."""
    now = _now()
    all_entries = entries(cfg, found)
    hits = [e for e in all_entries if matches(e, criteria, now)]
    chosen = sorted((e for e in hits if not is_protected(cfg, e)), key=lambda e: (_stamp(e.when) or "", e.rel))
    protected = [e for e in hits if is_protected(cfg, e)]
    games: dict[str, dict] = {}
    for e in all_entries:
        if e.game_key is None:
            continue
        game = games.setdefault(e.game_key, {
            "key": e.game_key, "label": _game_label(e.clip.game), "when": _stamp(e.when), "pinned": e.pinned, "count": 0,
        })
        game["count"] += 1
    per_category: dict[str, list[Entry]] = {}
    for e in all_entries:
        per_category.setdefault(e.clip.category or "", []).append(e)
    return {
        "enabled": True,
        "count": len(chosen),
        "totalBytes": sum(e.clip.size_bytes for e in chosen),
        "auto": _tally(e for e in chosen if not e.user_archived),
        "user": _tally(e for e in chosen if e.user_archived),
        "protected": _tally(protected),
        "items": [
            {
                "relPath": e.rel, "id": e.clip.clip_id, "title": str(e.clip.meta.get("title") or e.clip.video.stem),
                "category": e.clip.category, "gameKey": e.game_key, "when": _stamp(e.when), "sizeBytes": e.clip.size_bytes,
                "userArchived": e.user_archived,
            }
            for e in chosen
        ],
        "categories": [
            {"name": name, **_tally(per_category.get(name, []))} for name in categories.category_names(cfg)
        ],
        "games": sorted(games.values(), key=lambda g: g["when"] or "", reverse=True),
    }


def delete(cfg: Config, found: ClipScan, items: Iterable[str], mode: str) -> dict:
    """미리보기에서 받은 경로(클립 폴더 기준)의 클립만 지운다. 지금 훑은 목록에 없는 경로(이미 없어졌거나 밖을 가리키는 것)는 건드리지 않는다."""
    by_rel = {e.rel.casefold(): e for e in entries(cfg, found)}
    remove = make_auto_clip_deleter(cfg, mode)
    deleted = freed = skipped = missing = 0
    for rel in dict.fromkeys(items):
        entry = by_rel.get(rel.casefold())
        if entry is None:
            missing += 1
        elif is_protected(cfg, entry):
            skipped += 1
        else:
            remove(entry.clip)
            deleted += 1
            freed += entry.clip.size_bytes
    return {"deleted": deleted, "freedBytes": freed, "skippedProtected": skipped, "missing": missing}


@dataclass(frozen=True)
class Orphan:
    key: str
    library: Path
    clip_id: str
    meta: dict

    @property
    def meta_path(self) -> Path:
        return self.library / f"{self.clip_id}.json"


def reachable(cfg: Config) -> bool:
    """클립 영상 자리에 닿는가. 드라이브를 뺐으면 모든 클립의 영상이 없어 보이므로 그때는 아무것도 남은 정보로 보지 않는다."""
    return all(root.is_dir() for root in resolve_paths(cfg.paths).clip_roots)


def find_orphans(cfg: Config, found: ClipScan) -> list[Orphan]:
    """이어지는 영상이 하나도 없는 클립 정보(탐색기에서 영상만 지운 클립). 보여 주기만 하고 지우지 않는다."""
    if not reachable(cfg):
        return []
    resolved = resolve_paths(cfg.paths)
    source = {resolved.library_steam: "steam", resolved.library_vod: "vod"}
    linked = set(found.primary) | {(meta_dir, base) for meta_dir, _, base, _ in found.extras}
    return [
        Orphan(f"{source[library]}:{clip_id}", library, clip_id, meta)
        for library, metas in found.metas.items()
        for clip_id, meta in sorted(metas.items())
        if (library, clip_id) not in linked
    ]


def _orphan_files(cfg: Config, orphan: Orphan) -> list[Path]:
    files = [orphan.meta_path, resolve_thumbnail(orphan.meta_path, orphan.meta), proxy_file(resolve_paths(cfg.paths).proxy_cache, orphan.clip_id)]
    return [f for f in files if f is not None and f.is_file()]


def describe_orphan(cfg: Config, found: ClipScan, orphan: Orphan) -> dict:
    files = _orphan_files(cfg, orphan)
    owner = found.owners.get((orphan.library, orphan.clip_id))
    when = _parse_utc(orphan.meta.get("matchStartUtc")) or _mtime(orphan.meta_path)
    return {
        "key": orphan.key, "id": orphan.clip_id, "source": orphan.key.partition(":")[0],
        "title": str(orphan.meta.get("title") or orphan.clip_id), "when": _stamp(when),
        "gameKey": owner[0].name if owner else None, "files": len(files), "bytes": sum(f.stat().st_size for f in files),
    }


def delete_orphans(cfg: Config, found: ClipScan, keys: Iterable[str], mode: str) -> dict:
    """고른 남은 정보만 지운다. 지금 다시 훑어 아직도 영상이 없는 것만(그사이 드라이브를 다시 꽂았으면 건너뛴다)."""
    resolved = resolve_paths(cfg.paths)
    orphans = {o.key: o for o in find_orphans(cfg, found)}
    deleted = skipped = 0
    for key in dict.fromkeys(keys):
        orphan = orphans.get(key)
        if orphan is None:
            skipped += 1
            continue
        proxy = proxy_file(resolved.proxy_cache, orphan.clip_id)
        keep_records = cfg.retention.keep_game_records and orphan.library == resolved.library_steam
        delete_clip(
            orphan.meta_path, mode=mode, archive_dir=archive_dir_for(orphan.library),
            records_dir=records_dir_for(orphan.library) if keep_records else None,
            proxy=proxy if proxy.exists() else None,
        )
        folder, cand_id, _ = found.owners.get((orphan.library, orphan.clip_id), (None, None, {}))
        forget_saved_clip(folder, cand_id, orphan.clip_id)
        deleted += 1
    return {"deleted": deleted, "skipped": skipped}
