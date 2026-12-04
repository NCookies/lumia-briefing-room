import queue
import subprocess

import pytest

from lumia_briefing_room import ui_window
from lumia_briefing_room.ui_window import (
    MIN_SIZE,
    UiWindowLauncher,
    child_command,
    decide,
    initial_geometry,
    parse_command,
    should_navigate,
    wants_window,
)

URL = "http://lumia-briefingroom.localhost/"


def test_wants_window_unless_browser_is_forced():
    assert wants_window("webview") is True
    assert wants_window("") is True
    assert wants_window("something-else") is True
    assert wants_window("browser") is False
    assert wants_window(" Browser ") is False


def test_decide_prefers_existing_window_then_spawn_and_falls_back_to_browser():
    assert decide("webview", broken=False, alive=False) == "spawn"
    assert decide("webview", broken=False, alive=True) == "focus"
    assert decide("webview", broken=True, alive=False) == "browser"
    assert decide("browser", broken=False, alive=True) == "browser"


def test_child_command_reuses_the_exe_when_frozen_and_the_interpreter_in_dev():
    assert child_command(URL, frozen=True, executable="C:/app/Lumia.exe") == ["C:/app/Lumia.exe", "--ui-window", URL]
    assert child_command(URL, frozen=False, executable="python.exe") == [
        "python.exe", "-m", "lumia_briefing_room.cli.app", "--ui-window", URL,
    ]


def test_parse_command():
    assert parse_command(f"show {URL}\n") == ("show", URL)
    assert parse_command("show\n") == ("show", None)
    assert parse_command("quit") == ("quit", None)
    assert parse_command("") is None
    assert parse_command("dance now") is None


def test_should_navigate_only_for_a_specific_page_or_another_origin():
    current = "http://lumia-briefingroom.localhost/#/clips/abc"
    assert should_navigate(None, current) is False
    assert should_navigate(URL, current) is False
    assert should_navigate("http://lumia-briefingroom.localhost/#/clips/abc", current) is False
    assert should_navigate("http://lumia-briefingroom.localhost/#/steam", current) is True
    assert should_navigate("http://lumia-briefingroom.localhost:8765/", current) is True
    assert should_navigate(URL, None) is True


SCREEN = (0, 0, 2560, 1440)


def test_initial_geometry_defaults_without_saved_state():
    geo = initial_geometry(None, SCREEN)
    assert geo["width"] >= MIN_SIZE[0] and geo["height"] >= MIN_SIZE[1]
    assert "x" not in geo and geo["maximized"] is False


def test_initial_geometry_restores_saved_size_position_and_maximized():
    saved = {"x": 100, "y": 50, "width": 1500, "height": 1000, "maximized": True}
    assert initial_geometry(saved, SCREEN) == {"x": 100, "y": 50, "width": 1500, "height": 1000, "maximized": True}


def test_initial_geometry_drops_a_position_that_is_off_screen():
    geo = initial_geometry({"x": 4000, "y": 50, "width": 1200, "height": 800}, SCREEN)
    assert "x" not in geo and "y" not in geo
    assert (geo["width"], geo["height"]) == (1200, 800)


def test_initial_geometry_clamps_tiny_or_garbage_values():
    geo = initial_geometry({"x": 10, "y": 10, "width": 20, "height": "big"}, SCREEN)
    assert geo["width"] == MIN_SIZE[0]
    assert geo["height"] >= MIN_SIZE[1]
    assert initial_geometry("not a dict", SCREEN) == initial_geometry(None, SCREEN)


class FakeProc:
    def __init__(self, pid=42):
        self.pid = pid
        self.lines: queue.Queue = queue.Queue()
        self.written: list[str] = []
        self.returncode = None
        self.killed = False
        self.stdin_closed = False
        self.fail_writes = False
        proc = self

        class Stdin:
            def write(self, text):
                if proc.fail_writes or proc.returncode is not None:
                    raise BrokenPipeError
                proc.written.append(text)

            def flush(self):
                pass

            def close(self):
                proc.stdin_closed = True

        class Stdout:
            def __iter__(self):
                while True:
                    line = proc.lines.get()
                    if line is None:
                        return
                    yield line

        self.stdin = Stdin()
        self.stdout = Stdout()

    def say(self, line):
        self.lines.put(line)

    def exit(self, code):
        self.returncode = code
        self.lines.put(None)

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fake", timeout)
        return self.returncode

    def kill(self):
        self.killed = True
        self.exit(1)


def make_launcher(procs, *, shell="webview", ready_timeout=2.0, spawn_error=None):
    opened = []
    spawned = []
    allowed = []

    def spawn(cmd):
        if spawn_error:
            raise spawn_error
        spawned.append(cmd)
        return procs.pop(0)

    launcher = UiWindowLauncher(
        shell=lambda: shell,
        open_browser=opened.append,
        spawn=spawn,
        allow_foreground=allowed.append,
        ready_timeout=ready_timeout,
    )
    return launcher, opened, spawned, allowed


def test_browser_setting_opens_the_default_browser_without_spawning():
    launcher, opened, spawned, _ = make_launcher([], shell="browser")
    launcher.open(URL)
    assert opened == [URL] and spawned == []


def test_open_spawns_a_window_and_stays_quiet_once_it_is_ready():
    proc = FakeProc()
    launcher, opened, spawned, _ = make_launcher([proc])
    launcher.open(URL)
    proc.say("ready\n")
    launcher.wait_watch(2)
    assert len(spawned) == 1 and spawned[0][-1] == URL
    assert opened == []


def test_second_open_brings_the_existing_window_forward_instead_of_a_new_one():
    proc = FakeProc(pid=77)
    launcher, opened, spawned, allowed = make_launcher([proc])
    launcher.open(URL)
    proc.say("ready\n")
    launcher.wait_watch(2)

    launcher.open(URL)

    assert len(spawned) == 1
    assert proc.written == [f"show {URL}\n"]
    assert allowed == [77, 77]
    assert opened == []


def test_window_that_dies_before_ready_falls_back_to_the_browser_for_the_session():
    proc = FakeProc()
    launcher, opened, spawned, _ = make_launcher([proc])
    launcher.open(URL)
    proc.exit(3)
    launcher.wait_watch(2)
    assert opened == [URL]

    launcher.open(URL)
    assert opened == [URL, URL] and len(spawned) == 1


def test_window_closed_by_the_user_before_ready_is_not_a_failure():
    proc = FakeProc()
    launcher, opened, _, _ = make_launcher([proc])
    launcher.open(URL)
    proc.exit(0)
    launcher.wait_watch(2)
    assert opened == []


def test_window_that_never_gets_ready_is_killed_and_replaced_by_the_browser():
    proc = FakeProc()
    launcher, opened, _, _ = make_launcher([proc], ready_timeout=0.05)
    launcher.open(URL)
    launcher.wait_watch(2)
    assert proc.killed is True
    assert opened == [URL]


def test_spawn_failure_falls_back_to_the_browser():
    launcher, opened, _, _ = make_launcher([], spawn_error=OSError("no exe"))
    launcher.open(URL)
    assert opened == [URL]


def test_closed_window_is_spawned_again_on_the_next_open():
    first, second = FakeProc(), FakeProc()
    launcher, opened, spawned, _ = make_launcher([first, second])
    launcher.open(URL)
    first.say("ready\n")
    launcher.wait_watch(2)
    first.exit(0)

    launcher.open(URL)
    assert len(spawned) == 2 and opened == []


def test_broken_pipe_while_focusing_spawns_a_new_window():
    first, second = FakeProc(), FakeProc()
    launcher, opened, spawned, _ = make_launcher([first, second])
    launcher.open(URL)
    first.say("ready\n")
    launcher.wait_watch(2)
    first.fail_writes = True

    launcher.open(URL)
    assert len(spawned) == 2


def test_close_asks_the_window_to_quit_and_kills_it_if_it_hangs():
    proc = FakeProc()
    launcher, _, _, _ = make_launcher([proc])
    launcher.open(URL)
    proc.say("ready\n")
    launcher.wait_watch(2)

    launcher.close(timeout=0.01)

    assert proc.written[-1] == "quit\n"
    assert proc.stdin_closed is True
    assert proc.killed is True


def test_close_without_a_window_does_nothing():
    launcher, _, _, _ = make_launcher([])
    launcher.close()


def test_open_in_browser_always_uses_the_browser():
    proc = FakeProc()
    launcher, opened, spawned, _ = make_launcher([proc])
    launcher.open_in_browser(URL)
    assert opened == [URL] and spawned == []


def test_storage_lives_under_local_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("LUMIA_PROFILE", raising=False)
    assert ui_window.storage_dir() == tmp_path / "LumiaBriefingRoom" / "webview"
    assert ui_window.window_state_path().parent == tmp_path / "LumiaBriefingRoom"


def test_window_state_round_trips(monkeypatch, tmp_path):
    path = tmp_path / "window.json"
    ui_window.save_window_state({"x": 1, "y": 2, "width": 1300, "height": 900, "maximized": False}, path)
    assert ui_window.load_window_state(path) == {"x": 1, "y": 2, "width": 1300, "height": 900, "maximized": False}
    path.write_text("{broken", encoding="utf-8")
    assert ui_window.load_window_state(path) is None
    assert ui_window.load_window_state(tmp_path / "missing.json") is None


@pytest.mark.parametrize("platform,expected", [("win32", True), ("linux", False)])
def test_child_flags_hide_console_and_keep_normal_priority(platform, expected):
    flags = ui_window.child_flags(platform=platform)
    assert bool(flags) is expected
    if expected:
        assert flags & 0x08000000 and flags & 0x00000020


def test_icon_file_replaces_a_stale_icon(tmp_path, monkeypatch):
    from lumia_briefing_room import icon

    monkeypatch.setattr(ui_window, "app_data_dir", lambda: tmp_path)
    stale = tmp_path / "app.ico"
    stale.write_bytes(b"old icon")

    path = ui_window._icon_file()

    assert path == stale
    assert stale.read_bytes() == icon.save_ico(tmp_path / "fresh.ico").read_bytes()


def test_icon_file_keeps_the_existing_icon_when_it_cannot_be_rewritten(tmp_path, monkeypatch):
    from lumia_briefing_room import icon

    monkeypatch.setattr(ui_window, "app_data_dir", lambda: tmp_path)
    existing = tmp_path / "app.ico"
    existing.write_bytes(b"old icon")

    def fail(path):
        raise OSError("locked")

    monkeypatch.setattr(icon, "save_ico", fail)

    assert ui_window._icon_file() == existing


def test_icon_file_is_none_when_no_icon_can_be_made(tmp_path, monkeypatch):
    from lumia_briefing_room import icon

    monkeypatch.setattr(ui_window, "app_data_dir", lambda: tmp_path)

    def fail(path):
        raise OSError("locked")

    monkeypatch.setattr(icon, "save_ico", fail)

    assert ui_window._icon_file() is None


def test_taskbar_app_id_is_set_only_when_running_from_source():
    assert ui_window.taskbar_app_id(frozen=False) == "LumiaBriefingRoom.Dev"
    assert ui_window.taskbar_app_id(frozen=True) is None
