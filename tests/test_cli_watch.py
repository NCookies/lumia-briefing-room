from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from lumia_briefing_room.cli.watch import build_parser, default_player_log_dir, make_processor
from lumia_briefing_room.config import Config, PathsConfig, discover_ffmpeg
from lumia_briefing_room.pipeline.playerlog import MatchBoundary
from lumia_briefing_room.video.session import RecordingSession

FFMPEG_PATH = discover_ffmpeg()
requires_ffmpeg = pytest.mark.skipif(FFMPEG_PATH is None, reason="ffmpeg를 찾을 수 없다")


def test_build_parser_defaults():
    args = build_parser().parse_args([])
    assert args.game_mode is None  # 생략하면 검출 결과로 자동 판별한다(plan.md §10 C1-b)
    assert args.recording_root is None


def test_default_player_log_dir_points_to_eternal_return():
    path = default_player_log_dir()
    assert path.parts[-2:] == ("NimbleNeuron", "Eternal Return")


@requires_ffmpeg
def test_make_processor_runs_without_rescue(tmp_path, make_synthetic_session):
    session_dir = make_synthetic_session(
        tmp_path, width=64, height=48, fps=10, segment_frames=10, num_segments=5,
        start_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    cfg = Config(paths=PathsConfig(temp=tmp_path / "work", clips=tmp_path / "clips"))
    process = make_processor(
        cfg, FFMPEG_PATH, game_mode="battle_royale",
        k_templates=None, a_templates=None, hwaccel=None,
    )
    match = MatchBoundary(
        start_utc=datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc),
        end_utc=datetime(2026, 1, 1, 0, 0, 4, tzinfo=timezone.utc),
    )

    process(session_dir, match, False)  # 예외 없이 끝나면 통과 (탐지=0 이라 클립 없음)


@requires_ffmpeg
def test_make_processor_rescues_before_processing(tmp_path, make_synthetic_session):
    session_dir = make_synthetic_session(
        tmp_path, width=64, height=48, fps=10, segment_frames=10, num_segments=5,
        start_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    work_dir = tmp_path / "work"
    cfg = Config(paths=PathsConfig(temp=work_dir, clips=tmp_path / "clips"))
    process = make_processor(
        cfg, FFMPEG_PATH, game_mode="battle_royale",
        k_templates=None, a_templates=None, hwaccel=None,
    )
    match = MatchBoundary(
        start_utc=datetime(2026, 1, 1, 0, 0, 1, tzinfo=timezone.utc),
        end_utc=datetime(2026, 1, 1, 0, 0, 4, tzinfo=timezone.utc),
    )

    process(session_dir, match, True)

    rescued = work_dir / session_dir.name
    assert rescued.exists()
    assert (rescued / "session.mpd").exists()


def test_once_flag_defaults_to_off_and_can_be_enabled():
    from lumia_briefing_room.cli.watch import build_parser

    assert build_parser().parse_args([]).once is False
    assert build_parser().parse_args(["--once"]).once is True


def _analyzed_setup(tmp_path, monkeypatch, *, ended_ago_min, write_record=True):
    import json
    from unittest.mock import MagicMock

    from lumia_briefing_room.cli import watch
    from lumia_briefing_room.config import resolve_paths

    cfg = Config(paths=PathsConfig(temp=tmp_path / "work", clips=tmp_path / "clips"))
    monkeypatch.setattr(watch.RecordingSession, "load", staticmethod(lambda d: MagicMock()))
    monkeypatch.setattr(watch, "process_match", lambda *a, **k: [])
    end = datetime.now(timezone.utc) - timedelta(minutes=ended_ago_min)
    start = end - timedelta(minutes=20)
    key = f"{start:%Y%m%d_%H%M%S}"
    if write_record:
        folder = resolve_paths(cfg.paths).games_steam / key
        folder.mkdir(parents=True)
        (folder / "game.json").write_text(
            json.dumps({"candidates": [{"id": "a"}], "matchKills": 3, "matchAssists": 1,
                        "matchResult": {"placement": 2}}),
            encoding="utf-8",
        )
    seen = []
    process = watch.make_processor(
        cfg, Path("ffmpeg"), game_mode="battle_royale", k_templates=None, a_templates=None, hwaccel=None,
        on_analyzed=seen.append,
    )
    return process, MatchBoundary(start_utc=start, end_utc=end), key, seen


def test_processor_reports_finished_game_for_realtime_match(tmp_path, monkeypatch):
    process, match, key, seen = _analyzed_setup(tmp_path, monkeypatch, ended_ago_min=3)
    process(tmp_path, match, False)
    assert [(g.key, g.candidates, g.placement, g.kills, g.assists) for g in seen] == [(key, 1, 2, 3, 1)]


def test_processor_does_not_report_old_matches_or_missing_records(tmp_path, monkeypatch):
    process, match, _, seen = _analyzed_setup(tmp_path, monkeypatch, ended_ago_min=600)
    process(tmp_path, match, False)
    process, match, _, seen2 = _analyzed_setup(tmp_path, monkeypatch, ended_ago_min=3, write_record=False)
    process(tmp_path, match, False)
    assert seen == [] and seen2 == []


def test_processor_does_not_report_when_clip_cut_failed(tmp_path, monkeypatch):
    from lumia_briefing_room.cli import watch
    from lumia_briefing_room.pipeline.clip import ClipCutError

    process, match, _, seen = _analyzed_setup(tmp_path, monkeypatch, ended_ago_min=3)

    def fail(*a, **k):
        raise ClipCutError("x")

    monkeypatch.setattr(watch, "process_match", fail)
    process(tmp_path, match, False)
    assert seen == []
