"""E2E 용 서버 실행기: 브라우저·pywebview 를 열지 않고 API + frontend/dist 만 띄운다.

usage: python e2e/run_server.py --config <config.json> --port <port>
환경변수(LOCALAPPDATA·APPDATA·USERPROFILE)는 호출하는 쪽(e2e/world.py)이 임시 폴더로 바꿔 준다.
"""

import argparse
import json
import sys
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lumia_briefing_room.cli.serve import build_app  # noqa: E402
from lumia_briefing_room.config import load_config  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--fake-clipboard", type=Path, default=None, help="실제 클립보드 대신 이 파일에 복사 요청의 경로를 JSON 으로 남긴다")
    parser.add_argument("--fake-share", type=Path, default=None, help="공유를 가짜 인코더·가짜 수신기로 돌리고 받은 요청을 이 파일에 JSON 목록으로 남긴다")
    parser.add_argument("--fake-share-disabled", action="store_true", help="가짜 수신기가 공유 꺼짐(enabled:false)으로 답한다")
    args = parser.parse_args()
    if args.fake_clipboard is not None:
        from lumia_briefing_room import clipboard_files

        def record(paths) -> None:
            args.fake_clipboard.write_text(json.dumps([str(p) for p in paths]), encoding="utf-8")

        clipboard_files.copy_files = record
    app = build_app(load_config(args.config), config_path=args.config)
    if args.fake_share is not None:
        from fake_share import make_manager

        app.state.share_manager = make_manager(args.config, args.config.parent, args.fake_share, enabled=not args.fake_share_disabled)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning", log_config=None)


if __name__ == "__main__":
    main()
