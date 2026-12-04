"""열람 서버가 프로세스는 살아 있는데 포트만 닫히는 경우(2026-11-17 실측: 디스크가 꽉 찬 날 앱이 응답하지 않았다).

윈도우의 asyncio(ProactorEventLoop)는 연결을 받는(accept) 중에 OSError 가 한 번이라도 나면 듣던 소켓을 닫고 다시 받지 않는다
(`BaseProactorEventLoop._start_serving`). uvicorn 스레드와 트레이는 그대로 살아 있어 겉으로는 앱이 떠 있는데 화면이 안 열린다.
"""

import asyncio
import socket
import sys
import threading
import time

import pytest
from fastapi import FastAPI

from lumia_briefing_room.cli import app as cli_app
from lumia_briefing_room.cli import serve as serve_cli

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="윈도우 ProactorEventLoop 의 동작")


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def is_accepting(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1.0):
            return True
    except OSError:
        return False


def tiny_app() -> FastAPI:
    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    return app


def break_next_accept(server) -> None:
    """다음 accept 가 OSError(WinError 64 - 상대가 연결을 받기 전에 끊음)로 실패하게 한다. 연결을 하나 받으면 그 뒤 accept 에서 터진다."""
    loop = server.servers[0].get_loop()
    done = threading.Event()

    def patch():
        proactor = loop._proactor
        original = proactor.accept

        def failing(sock):
            proactor.accept = original
            raise OSError(64, "The specified network name is no longer available")

        proactor.accept = failing
        done.set()

    loop.call_soon_threadsafe(patch)
    assert done.wait(5)
    with socket.create_connection(("127.0.0.1", server.config.port), timeout=2):
        pass


def wait_for(predicate, timeout=5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return predicate()


def test_one_failed_accept_closes_the_port_while_the_server_thread_stays_alive():
    """재현: 앱이 프로세스만 살아 포트가 닫힌 채 응답하지 않던 모양 그대로다. 이 오류는 'asyncio' 로거로만 나가 앱 로그에 없었다."""
    port = free_port()
    server, thread = serve_cli.run_server_in_thread(tiny_app(), port=port)
    try:
        assert serve_cli.wait_until_started(server)
        assert is_accepting("127.0.0.1", port) and serve_cli.server_alive(server, thread)
        assert isinstance(server.servers[0].get_loop(), asyncio.ProactorEventLoop)

        break_next_accept(server)

        assert wait_for(lambda: not is_accepting("127.0.0.1", port))
        assert thread.is_alive()
        assert not serve_cli.server_alive(server, thread)
    finally:
        serve_cli.stop_server(server, thread)


def test_asyncio_errors_reach_the_app_log(tmp_path):
    from lumia_briefing_room.logsetup import LOGGERS

    assert "asyncio" in LOGGERS


def test_watchdog_brings_the_server_back_on_the_same_port(monkeypatch):
    port = free_port()
    app = tiny_app()
    monkeypatch.setattr(cli_app.serve_cli, "build_app", lambda cfg, *, config_path=None: app)
    monkeypatch.setattr(cli_app, "load_config", lambda path: "cfg")
    on_open = cli_app.make_on_open(host="127.0.0.1", port=port, open_browser=lambda url: None)
    on_open.ensure_server()
    try:
        assert on_open.revive_if_down() is False
        break_next_accept(on_open.current_server())
        assert wait_for(lambda: not is_accepting("127.0.0.1", port))

        assert on_open.revive_if_down() is True

        assert is_accepting("127.0.0.1", port)
        import urllib.request

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=5) as resp:
            assert resp.status == 200
        assert on_open.revive_if_down() is False
    finally:
        server = on_open.current_server()
        serve_cli.stop_server(server, on_open.current_thread())


def test_opening_the_screen_also_revives_a_dead_server(monkeypatch):
    port = free_port()
    app = tiny_app()
    monkeypatch.setattr(cli_app.serve_cli, "build_app", lambda cfg, *, config_path=None: app)
    monkeypatch.setattr(cli_app, "load_config", lambda path: "cfg")
    opened = []
    on_open = cli_app.make_on_open(host="127.0.0.1", port=port, open_browser=opened.append)
    on_open.ensure_server()
    try:
        break_next_accept(on_open.current_server())
        assert wait_for(lambda: not is_accepting("127.0.0.1", port))
        on_open()
        assert is_accepting("127.0.0.1", port) and len(opened) == 1
    finally:
        serve_cli.stop_server(on_open.current_server(), on_open.current_thread())


def test_watchdog_gives_up_quietly_when_the_port_is_taken_by_someone_else(monkeypatch):
    """다시 띄우기가 실패하면(다른 프로그램이 포트를 잡음) 주기마다 다시 시도해 로그를 채우지 않는다. 사용자가 "열기" 를 누르면 다시 시도한다."""
    starts = []

    class DeadThread:
        def is_alive(self):
            return False

    class NeverStarted:
        started = False
        should_exit = False
        servers = []

    monkeypatch.setattr(cli_app.serve_cli, "build_app", lambda cfg, *, config_path=None: "app")
    monkeypatch.setattr(cli_app, "load_config", lambda path: "cfg")
    monkeypatch.setattr(
        cli_app.serve_cli, "run_server_in_thread",
        lambda app, *, host, port: (starts.append(port), (NeverStarted(), DeadThread()))[1],
    )
    monkeypatch.setattr(cli_app.serve_cli, "wait_until_started", lambda server, **kw: False)
    on_open = cli_app.make_on_open(port=1, open_browser=lambda url: None)
    on_open.ensure_server()

    assert on_open.revive_if_down() is False
    assert on_open.revive_if_down() is False
    assert starts == [1]


def test_watch_server_loop_checks_until_stopped():
    calls = []
    stop = threading.Event()

    class OnOpen:
        def revive_if_down(self):
            calls.append(1)
            if len(calls) == 3:
                stop.set()
            return False

    cli_app.watch_server(OnOpen(), stop, interval_sec=0.01)
    assert len(calls) == 3
