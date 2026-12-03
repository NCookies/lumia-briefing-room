from datetime import datetime, timedelta, timezone

from lumia_briefing_room.analysis_notice import (
    AnalysisAnnouncer,
    AnalyzedGame,
    PendingGame,
    game_route,
    is_realtime,
    notice_text,
    summarize_game,
)

KEY = "20260101_000001"


def record(**over):
    base = {
        "candidates": [{"id": "a"}, {"id": "b"}],
        "matchKills": 5,
        "matchAssists": 2,
        "matchResult": {"placement": 3, "total": 8, "nickname": "누군가"},
    }
    base.update(over)
    return base


def test_summarize_reads_candidates_rank_and_ka():
    game = summarize_game(KEY, record())
    assert game == AnalyzedGame(key=KEY, candidates=2, placement=3, kills=5, assists=2)


def test_summarize_tolerates_missing_parts():
    game = summarize_game(KEY, {"candidates": [], "matchResult": None})
    assert game == AnalyzedGame(key=KEY, candidates=0, placement=None, kills=None, assists=None)


def test_text_full_and_minimal_without_nickname():
    assert notice_text(summarize_game(KEY, record())) == "분석 완료 · 후보 2개 · 3위 · K5 A2"
    text = notice_text(AnalyzedGame(key=KEY, candidates=0, placement=None, kills=None, assists=None))
    assert text == "분석 완료 · 후보 없음"
    assert "누군가" not in notice_text(summarize_game(KEY, record()))


def test_text_kills_only_when_assists_unknown():
    game = AnalyzedGame(key=KEY, candidates=1, placement=1, kills=0, assists=None)
    assert notice_text(game) == "분석 완료 · 후보 1개 · 1위 · K0"


def test_game_route_is_hash_route():
    assert game_route(KEY) == "#/steam/game/20260101_000001"


def test_is_realtime_only_for_recently_ended_matches():
    now = datetime(2026, 1, 1, 1, 0, tzinfo=timezone.utc)
    assert is_realtime(now - timedelta(minutes=10), now)
    assert not is_realtime(now - timedelta(hours=5), now)


def test_pending_game_expires_and_is_taken_once():
    clock = [100.0]
    pending = PendingGame(window_sec=600, clock=lambda: clock[0])
    assert pending.take() is None
    pending.remember(KEY)
    clock[0] += 599
    assert pending.take() == KEY
    assert pending.take() is None
    pending.remember(KEY)
    clock[0] += 601
    assert pending.take() is None


def test_pending_game_keeps_latest_game_only():
    pending = PendingGame(window_sec=600, clock=lambda: 0.0)
    pending.remember("a")
    pending.remember("b")
    assert pending.take() == "b"


def make_announcer(enabled=True):
    shown = []
    pending = PendingGame(window_sec=600, clock=lambda: 0.0)
    announcer = AnalysisAnnouncer(enabled=lambda: enabled, pending=pending)
    announcer.set_notifier(lambda title, message: shown.append((title, message)))
    return announcer, pending, shown


def test_announcer_notifies_and_remembers_game():
    announcer, pending, shown = make_announcer()
    announcer(summarize_game(KEY, record()))
    assert shown == [("루미아 브리핑룸", "분석 완료 · 후보 2개 · 3위 · K5 A2")]
    assert pending.take() == KEY


def test_announcer_silent_when_setting_off_and_does_not_remember():
    announcer, pending, shown = make_announcer(enabled=False)
    announcer(summarize_game(KEY, record()))
    assert shown == []
    assert pending.take() is None


def test_announcer_without_notifier_still_remembers_and_swallows_errors():
    pending = PendingGame(window_sec=600, clock=lambda: 0.0)
    announcer = AnalysisAnnouncer(enabled=lambda: True, pending=pending)
    announcer(summarize_game(KEY, record()))
    assert pending.take() == KEY

    def boom(title, message):
        raise OSError("no tray")

    announcer.set_notifier(boom)
    announcer(summarize_game(KEY, record()))
    assert pending.take() == KEY


def test_take_route_returns_hash_route_of_pending_game_once():
    from lumia_briefing_room.analysis_notice import take_route

    pending = PendingGame(window_sec=600, clock=lambda: 0.0)
    assert take_route(pending) is None
    pending.remember(KEY)
    assert take_route(pending) == "#/steam/game/20260101_000001"
    assert take_route(pending) is None
