"""이미 저장된 게임의 초상화를 풀영상 앞부분의 루트 선택 화면(캐릭터 확정)에서 다시 자른다.

usage:
    python tools/backfill_portraits.py [--games-dir DIR] [--clips-dir DIR] [--ffmpeg PATH] [--vod] [--force] [게임키 ...]

대상: 루트 선택에서 자르지 않은 게임(`portraitsSource` 가 없거나 `character_select`). `--force` 면 전부 다시 자른다.
게임키를 주면 그 게임만. 선택 화면을 못 찾으면 옛 초상화를 그대로 둔다. 풀영상이 없는 게임·코발트는 건너뛴다.
스팀 게임은 그 게임 클립이 쓰는 초상화 사본도 바꾼다. `--vod` 는 영상 파일 게임 폴더를 본다(클립 사본은 그대로).
앱이 실행 중이어도 되지만, 게임 목록은 새로고침해야 바뀐 그림이 보인다.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lumia_briefing_room.config import discover_ffmpeg  # noqa: E402
from lumia_briefing_room.pipeline.portrait_backfill import backfill_game_portraits  # noqa: E402
from lumia_briefing_room.pipeline.portrait_scan import find_full_video_portraits  # noqa: E402
from lumia_briefing_room.tool_paths import app_paths  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keys", nargs="*", help="다시 자를 게임키(생략하면 대상 전부)")
    parser.add_argument("--games-dir", type=Path, default=None, help="게임 기록 폴더(기본: 앱 설정의 풀영상 폴더)")
    parser.add_argument("--clips-dir", type=Path, default=None, help="클립 정보 폴더(기본: 앱 데이터 library\\steam)")
    parser.add_argument("--ffmpeg", type=Path, default=None)
    parser.add_argument("--vod", action="store_true", help="영상 파일 게임 폴더를 본다")
    parser.add_argument("--force", action="store_true", help="루트 선택에서 자른 게임도 다시 자른다")
    args = parser.parse_args()
    paths = app_paths()
    games_dir = args.games_dir or (paths.games_vod if args.vod else paths.games_steam)
    clips_dir = None if args.vod else (args.clips_dir or paths.library_steam)

    ffmpeg = args.ffmpeg or discover_ffmpeg()
    if ffmpeg is None:
        raise SystemExit("ffmpeg를 찾을 수 없다")

    report = backfill_game_portraits(
        games_dir, clips_dir,
        find=lambda video: find_full_video_portraits(video, ffmpeg_path=ffmpeg),
        keys=args.keys or None, force=args.force,
        on_game=lambda key, text: print(f"{key}: {text}", flush=True),
    )
    print(
        f"{report.filled}개 다시 자름(클립 사본 {report.clips}개), 대상 아님 {report.skipped}, "
        f"풀영상 없음 {report.no_video}, 못 찾음 {report.not_found}, 실패 {report.failed}"
    )


if __name__ == "__main__":
    main()
