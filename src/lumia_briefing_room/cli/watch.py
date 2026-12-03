"""Player.log 를 실시간으로 감시하며 매치가 끝날 때마다 자동으로 클립을 뽑는다.

SPEC §3/§7.2 의 실제 배선: Player.log 를 주기적으로 훑어 끝난 경기를 처리한다(run_polling; 부팅 시 백로그도 같은 경로).
Ctrl+C 로 멈출 때까지 끝나지 않는다.

usage:
    python -m lumia_briefing_room.cli.watch --recording-root "H:\\steam video\\video"
        [--config PATH] [--ffmpeg PATH] [--game-mode battle_royale|cobalt]
        [--k-templates PATH] [--a-templates PATH] [--hwaccel NAME] [--player-log-dir PATH]

--game-mode 를 생략하면 검출 결과로 자동 판별한다(plan.md §10 C1-b).
"""

import argparse
import logging
import os
import time
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from lumia_briefing_room import startup
from lumia_briefing_room.analysis_notice import AnalyzedGame, is_realtime, summarize_game
from lumia_briefing_room.config import (
    FFMPEG_NOT_FOUND_MESSAGE,
    Config,
    discover_ffmpeg,
    load_config,
    resolve_paths,
)
from lumia_briefing_room.detect.counter import load_templates
from lumia_briefing_room.pipeline.clip import ClipCutError
from lumia_briefing_room.pipeline.game_files import load_game
from lumia_briefing_room.pipeline.game_store import game_key
from lumia_briefing_room.pipeline.ffmpeg_errors import describe_clip_error, is_disk_full_error
from lumia_briefing_room.pipeline.nickname import learn_nickname
from lumia_briefing_room.pipeline.orchestrator import process_match
from lumia_briefing_room.pipeline.disk_alert import check_and_notify, report_full_video_failure, report_recording_stopped
from lumia_briefing_room.pipeline.playerlog import MatchBoundary
from lumia_briefing_room.pipeline.watch_failures import WatchFailureTracker
from lumia_briefing_room.pipeline.watcher import (
    ProcessCallback,
    ProcessedState,
    discover_backlog,
    resolve_buffer_minutes,
    rescue_copy,
    run_polling,
)
from lumia_briefing_room.steam_paths import resolve_recording_root
from lumia_briefing_room.telemetry.runtime_stats import record_analysis
from lumia_briefing_room.video.segments import segment_time_range
from lumia_briefing_room.video.session import RecordingSession

log = logging.getLogger("lumia_briefing_room.watch")


def default_player_log_dir() -> Path:
    local_low = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "AppData" / "LocalLow"
    return local_low / "NimbleNeuron" / "Eternal Return"


def make_processor(
    cfg: Config,
    ffmpeg_path: Path,
    *,
    game_mode: str | None,
    k_templates: dict | None,
    a_templates: dict | None,
    hwaccel: str | None,
    config_path: Path | None = None,
    on_analyzed: Callable[[AnalyzedGame], None] | None = None,
) -> ProcessCallback:
    resolved = resolve_paths(cfg.paths)

    def _process(session_dir: Path, match: MatchBoundary, rescue: bool) -> None:
        session = RecordingSession.load(session_dir)
        check_and_notify(cfg)

        if rescue:
            seg_range = segment_time_range(session, match.start_utc, match.end_utc)
            rescued_dir = rescue_copy(session, seg_range, resolved.temp)
            session = RecordingSession.load(rescued_dir)
            log.info("남은 여유가 적어 원본을 먼저 복사함: %s", rescued_dir)

        started = time.monotonic()
        try:
            written = process_match(
                session, match.start_utc, match.end_utc, cfg,
                ffmpeg_path=ffmpeg_path, game_mode=game_mode,
                k_templates=k_templates, a_templates=a_templates, hwaccel=hwaccel,
                on_result=lambda r: learn_nickname(config_path, r.nickname),
                on_full_video_error=report_full_video_failure,
                on_recording_stopped=report_recording_stopped,
            )
        except ClipCutError as exc:
            log.warning("클립 생성 실패(세그먼트 없음): %s", exc)
            return
        record_analysis(
            time.monotonic() - started, (match.end_utc - match.start_utc).total_seconds(), bool(hwaccel)
        )

        log.info("매치 %s: 클립 %d개", match.start_utc.isoformat(), len(written))
        if on_analyzed is not None and is_realtime(match.end_utc, datetime.now(timezone.utc)):
            _report_analyzed(resolved.games_steam, match, on_analyzed)

    return _process


def _report_analyzed(games_dir: Path, match: MatchBoundary, on_analyzed: Callable[[AnalyzedGame], None]) -> None:
    key = game_key(match.start_utc)
    try:
        on_analyzed(summarize_game(key, load_game(games_dir, key)))
    except Exception:
        log.info("분석 완료를 알리지 못했다: %s", key, exc_info=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--ffmpeg", type=Path, default=None)
    parser.add_argument("--recording-root", type=Path, default=None)
    parser.add_argument("--player-log-dir", type=Path, default=None)
    parser.add_argument("--game-mode", default=None, choices=["battle_royale", "cobalt"])
    parser.add_argument("--k-templates", type=Path, default=None)
    parser.add_argument("--a-templates", type=Path, default=None)
    parser.add_argument("--hwaccel", type=str, default=None)
    parser.add_argument("--once", action="store_true", help="백로그만 처리하고 종료한다")
    return parser


def run(
    args: argparse.Namespace,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    should_stop: Callable[[], bool] = lambda: False,
    failure_tracker: WatchFailureTracker | None = None,
    on_analyzed: Callable[[AnalyzedGame], None] | None = None,
) -> None:
    cfg = load_config(args.config)
    ffmpeg_path = args.ffmpeg or discover_ffmpeg()
    if ffmpeg_path is None:
        raise SystemExit(FFMPEG_NOT_FOUND_MESSAGE)

    recording_root = args.recording_root or resolve_recording_root(cfg.paths.steam_recording)
    if recording_root is None:
        raise SystemExit(
            "녹화 폴더를 찾을 수 없다 - 스팀 배경 녹화를 한 번도 설정한 적이 없거나 "
            "스팀이 이 계정으로 설치되어 있지 않은 것으로 보인다. "
            "--recording-root 또는 paths.steamRecording 설정으로 직접 지정할 것."
        )

    player_log_dir = args.player_log_dir or cfg.watch.player_log or default_player_log_dir()
    player_log = player_log_dir / "Player.log"
    player_prev_log = player_log_dir / "Player-prev.log"

    k_templates = load_templates(args.k_templates) if args.k_templates else None
    a_templates = load_templates(args.a_templates) if args.a_templates else None
    process = make_processor(
        cfg, ffmpeg_path, game_mode=args.game_mode,
        k_templates=k_templates, a_templates=a_templates, hwaccel=args.hwaccel,
        config_path=args.config, on_analyzed=on_analyzed,
    )

    local_tz = datetime.now().astimezone().tzinfo
    resolved = resolve_paths(cfg.paths)
    resolved.temp.mkdir(parents=True, exist_ok=True)
    state_path = resolved.temp / "processed_matches.json"
    buffer_minutes = resolve_buffer_minutes(cfg, recording_root)
    tracker = failure_tracker or WatchFailureTracker(resolved.temp / "watch_failures.json")

    def read_matches():
        return discover_backlog(player_log, player_prev_log, local_tz=local_tz)

    def handle_failure(key: str, match: MatchBoundary, exc: BaseException) -> None:
        tracker.record_failure(
            key, match_start_utc=match.start_utc,
            message=describe_clip_error(exc), disk_full=is_disk_full_error(exc),
        )

    state = ProcessedState.load(state_path)
    log.info("Player.log 감시 시작(%.1f초마다 훑는다): %s", cfg.watch.poll_interval_ms / 1000, player_log)
    run_polling(
        read_matches=read_matches, state=state, state_path=state_path,
        recording_root=recording_root, now=now,
        delay_sec=cfg.watch.delay_sec,
        rescue_threshold_min=cfg.watch.rescue_threshold_min,
        buffer_minutes=buffer_minutes,
        process=process,
        poll_interval_sec=cfg.watch.poll_interval_ms / 1000,
        should_stop=should_stop,
        once=args.once,
        on_failure=handle_failure,
        on_success=tracker.record_success,
        retry_requested=tracker.pop_retry_requests,
    )


def main(argv: list[str] | None = None) -> None:
    startup.setup_logging()
    startup.install_excepthooks()
    run(build_parser().parse_args(argv))


if __name__ == "__main__":
    main()
