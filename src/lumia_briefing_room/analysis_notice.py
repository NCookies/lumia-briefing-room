"""경기 분석이 끝났다는 Windows 알림과, 그 알림을 눌렀을 때 열 게임을 정한다.

pystray 의 풍선 알림은 알림마다 클릭 콜백을 주지 않는다. 그래서 "마지막으로 끝난 게임"을 잠깐 기억해 두고
(`PendingGame`), 알림 클릭(`tray.hook_balloon_click`)이나 그 뒤 첫 "열기"가 그 게임 주소로 열리게 한다.
"""

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import quote

log = logging.getLogger("lumia_briefing_room.analysis_notice")

NOTICE_TITLE = "루미아 브리핑룸"
REALTIME_MAX_AGE_MIN = 30
PENDING_WINDOW_SEC = 600.0


@dataclass(frozen=True)
class AnalyzedGame:
    key: str
    candidates: int
    placement: int | None
    kills: int | None
    assists: int | None


def summarize_game(key: str, record: dict) -> AnalyzedGame:
    result = record.get("matchResult") or {}
    return AnalyzedGame(
        key=key,
        candidates=len(record.get("candidates") or []),
        placement=result.get("placement"),
        kills=record.get("matchKills"),
        assists=record.get("matchAssists"),
    )


def notice_text(game: AnalyzedGame) -> str:
    parts = ["분석 완료", f"후보 {game.candidates}개" if game.candidates else "후보 없음"]
    if game.placement is not None:
        parts.append(f"{game.placement}위")
    if game.kills is not None:
        parts.append(f"K{game.kills}" + (f" A{game.assists}" if game.assists is not None else ""))
    return " · ".join(parts)


def game_route(key: str) -> str:
    return f"#/steam/game/{quote(key, safe='')}"


def is_realtime(match_end: datetime, now: datetime, *, max_age_min: int = REALTIME_MAX_AGE_MIN) -> bool:
    """앱이 꺼져 있던 동안 끝난 경기를 부팅 때 몰아 분석하는 경우는 방금 끝난 게임이 아니라 알리지 않는다."""
    return now - match_end <= timedelta(minutes=max_age_min)


class PendingGame:
    def __init__(self, *, window_sec: float = PENDING_WINDOW_SEC, clock: Callable[[], float] = time.monotonic):
        self._window = window_sec
        self._clock = clock
        self._lock = threading.Lock()
        self._item: tuple[str, float] | None = None

    def remember(self, key: str) -> None:
        with self._lock:
            self._item = (key, self._clock())

    def take(self) -> str | None:
        with self._lock:
            item, self._item = self._item, None
        if item is None or self._clock() - item[1] > self._window:
            return None
        return item[0]


def take_route(pending: PendingGame) -> str | None:
    key = pending.take()
    return game_route(key) if key else None


class AnalysisAnnouncer:
    def __init__(self, *, enabled: Callable[[], bool], pending: PendingGame):
        self._enabled = enabled
        self._pending = pending
        self._notifier: Callable[[str, str], None] | None = None

    def set_notifier(self, notifier: Callable[[str, str], None] | None) -> None:
        self._notifier = notifier

    def __call__(self, game: AnalyzedGame) -> None:
        try:
            if not self._enabled():
                return
        except Exception:
            log.info("분석 완료 알림 설정을 읽지 못했다", exc_info=False)
            return
        self._pending.remember(game.key)
        if self._notifier is None:
            return
        try:
            self._notifier(NOTICE_TITLE, notice_text(game))
        except Exception:
            log.info("분석 완료 알림을 띄우지 못했다", exc_info=False)
