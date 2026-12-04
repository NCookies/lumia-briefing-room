"""조용히 실패하던 상태를 화면 배너·옵션으로 알리는지."""

import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import expect


class _Rejecting(BaseHTTPRequestHandler):
    def _reject(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        body = b'{"detail": "invalid token"}'
        self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_POST = _reject
    do_DELETE = _reject

    def log_message(self, *args) -> None:
        pass


@pytest.fixture
def rejecting_receiver():
    """토큰이 바뀐 수신 서버를 흉내 낸다(모든 요청에 401). 실제 서버에는 연결하지 않는다."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Rejecting)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_N02_server_rejecting_the_token_shows_an_update_notice_and_transmission_state(
    go, page, world, launch, rejecting_receiver, shot
):
    world.seed_default_games()
    launch(extra_config={
        "app": {"mode": "release"},
        "telemetry": {"serverUrl": rejecting_receiver, "apiToken": "old-token"},
    })
    go("#/steam")
    page.get_by_role("button", name=re.compile("옵션")).click()
    page.get_by_role("button", name="정보·진단").click()
    page.get_by_role("button", name="진단 정보 보내기").click()
    page.get_by_role("button", name="이 내용을 서버로 보내기").click()
    expect(page.get_by_text(re.compile(r"HTTP 401"))).to_be_visible()
    page.reload()
    page.wait_for_load_state("networkidle")

    banner = page.get_by_role("alert").filter(has_text="서버로 보내지 못하고 있습니다")
    expect(banner).to_be_visible(timeout=15000)
    expect(banner).to_contain_text("서버 연결 정보가 바뀌었습니다. 업데이트해 주세요")

    page.get_by_role("button", name=re.compile("옵션")).click()
    page.get_by_role("button", name="정보·진단").click()
    expect(page.get_by_test_id("telemetry-auth-rejected")).to_contain_text("업데이트해 주세요")
    shot("401-안내")


def _unplugged_drive() -> str:
    for letter in "ZYXWVUTSRQPONMLKJIHG":
        if not os.path.exists(f"{letter}:\\"):
            return str(Path(f"{letter}:/") / "Lumia")
    pytest.skip("비어 있는 드라이브 문자가 없다")


def test_L17_unplugged_storage_drive_says_so_instead_of_an_empty_game_list(go, page, world, launch, shot):
    root = _unplugged_drive()
    launch(extra_config={"paths": {"root": root}})
    go("#/steam")
    panel = page.get_by_test_id("steam-storage-missing")
    expect(panel).to_contain_text("풀영상 드라이브를 찾을 수 없습니다")
    expect(panel).to_contain_text(str(Path(root) / "full_video"))
    expect(page.get_by_test_id("steam-empty")).to_have_count(0)
    expect(page.get_by_role("alert").filter(has_text="풀영상 드라이브를 찾을 수 없습니다")).to_be_visible(timeout=15000)
    shot("드라이브-없음")
