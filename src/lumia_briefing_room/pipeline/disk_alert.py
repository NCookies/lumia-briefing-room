"""저장 공간을 재서 부족하면 알림을 올리고, 충분해지면 알림을 거둔다. (plan-fullvideo.md §3.4)"""

from __future__ import annotations

import logging
from pathlib import Path

from lumia_briefing_room.config import Config, resolve_paths
from lumia_briefing_room.pipeline.disk_space import DiskStatus, check_disk
from lumia_briefing_room.pipeline.notices import NoticeCenter, notices
from lumia_briefing_room.pipeline.storage_presence import missing_storage

log = logging.getLogger(__name__)

DISK_LOW = "disk_low"
FULL_VIDEO_FAILED = "full_video_failed"
RECORDING_STOPPED = "recording_stopped"
STORAGE_MISSING = "storage_missing"


def disk_status(cfg: Config) -> DiskStatus:
    return check_disk(resolve_paths(cfg.paths).games_steam, min_free_gb=cfg.paths.min_free_gb)


def report_storage(cfg: Config, center: NoticeCenter = notices) -> Path | None:
    """저장 드라이브가 빠져 있으면 그 폴더를 알리고 돌려준다. 다시 보이면 알림을 거둔다."""
    return notify_storage(missing_storage(cfg.paths), center)


def notify_storage(missing: Path | None, center: NoticeCenter = notices) -> Path | None:
    if missing is None:
        center.clear(STORAGE_MISSING)
        return None
    center.post(
        STORAGE_MISSING,
        f"{missing} 를 찾을 수 없습니다. 외장 드라이브라면 연결해 주세요 — 연결하면 게임 목록이 다시 보입니다. "
        "그동안 자동 정리는 멈추고, 끝난 게임은 저장하지 못할 수 있습니다.",
        title="풀영상 드라이브를 찾을 수 없습니다",
    )
    return missing


def check_and_notify(cfg: Config, center: NoticeCenter = notices) -> DiskStatus | None:
    """게임 처리 전과 앱 시작 때 부른다. 저장 드라이브가 없으면 그것을 알리고, 그 밖에 잴 수 없으면 조용히 넘어간다."""
    if report_storage(cfg, center) is not None:
        return None
    try:
        status = disk_status(cfg)
    except OSError:
        log.warning("저장 공간을 확인하지 못했다", exc_info=True)
        return None
    if status.low:
        center.post(DISK_LOW, status.message, title="저장 공간이 부족합니다")
    else:
        center.clear(DISK_LOW)
    return status


def report_recording_stopped(message: str, center: NoticeCenter = notices) -> None:
    center.post(RECORDING_STOPPED, message, title="스팀 녹화가 멈췄습니다")


def report_full_video_failure(message: str, center: NoticeCenter = notices) -> None:
    center.post(FULL_VIDEO_FAILED, message, title="풀영상을 저장하지 못했습니다")
