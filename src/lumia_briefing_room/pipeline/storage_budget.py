"""설정 하나로 자동 정리를 계획·실행·미리보기한다. 앱 서버·트레이 정리 주기·미리보기 캐시가 모두 이것을 거친다(같은 기준). (spec/pipeline.md §9)"""

from __future__ import annotations

from datetime import datetime

from lumia_briefing_room.config import Config, RetentionConfig, discover_ffmpeg, resolve_paths
from lumia_briefing_room.pipeline import game_cleanup as gc
from lumia_briefing_room.pipeline.auto_clips import AutoClip, find_auto_clips, make_auto_clip_deleter
from lumia_briefing_room.pipeline.preserve_before_delete import make_preserver
from lumia_briefing_room.pipeline.vod_dates import make_vod_day_lookup


def _auto_clips(cfg: Config, retention: RetentionConfig) -> list[AutoClip]:
    return find_auto_clips(cfg) if retention.budget_version >= 2 else []


def _args(cfg: Config, retention: RetentionConfig | None) -> tuple[RetentionConfig, dict]:
    retention = retention or cfg.retention
    kwargs = {"vod_day": make_vod_day_lookup(cfg)}
    if retention.auto_clean_enabled:
        kwargs["auto_clips"] = _auto_clips(cfg, retention)
    return retention, kwargs


def plan(cfg: Config, retention: RetentionConfig | None = None, *, now: datetime | None = None) -> gc.GameCleanupPlan:
    retention, kwargs = _args(cfg, retention)
    return gc.plan_game_cleanup(resolve_paths(cfg.paths).games_dirs, retention, now=now, **kwargs)


def run(cfg: Config, *, now: datetime | None = None) -> gc.GameCleanupPlan:
    retention, kwargs = _args(cfg, None)
    preserve = make_preserver(cfg, discover_ffmpeg()) if retention.preserve_before_delete else None
    return gc.run_game_cleanup(
        resolve_paths(cfg.paths).games_dirs, retention, now=now, preserve=preserve,
        delete_clip=make_auto_clip_deleter(cfg), **kwargs,
    )


def preview(cfg: Config) -> dict[str, dict]:
    retention, kwargs = _args(cfg, None)
    return gc.game_cleanup_preview(resolve_paths(cfg.paths).games_dirs, retention, **kwargs)


def usage(cfg: Config, retention: RetentionConfig | None = None) -> dict:
    retention = retention or cfg.retention
    counted = gc.budget_usage(
        resolve_paths(cfg.paths).games_dirs, retention, vod_day=make_vod_day_lookup(cfg), auto_clips=_auto_clips(cfg, retention),
    )
    return {
        **counted,
        "autoCleanEnabled": retention.auto_clean_enabled,
        "limitGb": retention.max_total_gb,
        "budgetVersion": retention.budget_version,
    }


def describe(plan: gc.GameCleanupPlan) -> dict:
    return {
        "toDelete": len(plan.to_delete),
        "autoClips": len(plan.clips_to_delete),
        "bytesToFree": plan.bytes_to_free,
        "preserveClips": plan.preserve_clips,
        "heldBack": len(plan.held_back),
    }
