"""열람 UI 전용 창(pywebview·WebView2)을 트레이와 다른 프로세스로 띄운다.

pystray 의 `icon.run()` 과 pywebview 의 `webview.start()` 는 둘 다 메인 스레드를 요구해 한 프로세스에 둘 수 없다.
트레이 프로세스는 같은 exe(소스에서는 같은 인터프리터)를 `--ui-window <주소>` 로 띄워 창만 맡긴다.
트레이 → 창 명령은 표준 입력 한 줄(`show <주소>`, `quit`), 창 → 트레이 는 표준 출력 `ready` 한 줄이다.
표준 입력이 닫히면(트레이가 죽으면) 창도 닫힌다. 창을 못 띄우면 기본 브라우저로 연다.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlsplit

from lumia_briefing_room import paths, procs
from lumia_briefing_room.config import _default_local_appdata

log = logging.getLogger("lumia_briefing_room.ui_window")

SHELL_BROWSER = "browser"
READY = "ready"
TITLE = "루미아 브리핑룸"
BACKGROUND = "#000000"
DEFAULT_SIZE = (1440, 900)
MIN_SIZE = (960, 600)
READY_TIMEOUT_SEC = 45.0
CHILD_READY_TIMEOUT_SEC = 30.0
QUIT_WAIT_SEC = 5.0
EXIT_FAILED = 3
NORMAL_PRIORITY_CLASS = 0x00000020
ASFW_ANY = 0xFFFFFFFF
_MIN_VISIBLE = 100


def wants_window(shell) -> bool:
    """`ui.shell` 이 `browser` 면 기본 브라우저, 그 밖의 값(기본 `webview`)은 전용 창."""
    return str(shell or "").strip().lower() != SHELL_BROWSER


def decide(shell, *, broken: bool, alive: bool) -> str:
    if not wants_window(shell) or broken:
        return "browser"
    return "focus" if alive else "spawn"


def child_command(url: str, *, frozen: bool | None = None, executable: str | None = None) -> list[str]:
    frozen = paths.is_frozen() if frozen is None else frozen
    executable = executable or sys.executable
    if frozen:
        return [executable, "--ui-window", url]
    return [executable, "-m", "lumia_briefing_room.cli.app", "--ui-window", url]


def child_flags(*, platform: str | None = None) -> int:
    """콘솔 창 없이, 앱이 보통 이하로 낮춘 우선순위를 물려받지 않게(브라우저와 같은 보통) 띄운다."""
    if (platform or sys.platform) != "win32":
        return 0
    return procs.CREATE_NO_WINDOW | NORMAL_PRIORITY_CLASS


def parse_command(line: str) -> tuple[str, str | None] | None:
    parts = (line or "").strip().split(maxsplit=1)
    if not parts or parts[0] not in ("show", "quit"):
        return None
    return parts[0], (parts[1] if len(parts) > 1 else None)


def should_navigate(requested: str | None, current: str | None) -> bool:
    """창을 다시 부를 때 주소를 옮길지. 첫 화면 주소로 부르면 보던 화면을 그대로 둔다."""
    if not requested:
        return False
    if not current:
        return True
    want, now = urlsplit(requested), urlsplit(current)
    if (want.scheme, want.netloc) != (now.scheme, now.netloc):
        return True
    if want.path in ("", "/") and not want.query and not want.fragment:
        return False
    return requested != current


def app_data_dir() -> Path:
    return _default_local_appdata() / paths.app_folder_name()


def storage_dir() -> Path:
    """WebView2 사용자 데이터(localStorage·캐시). 비공개 모드가 아니라 재시작해도 남는다."""
    return app_data_dir() / "webview"


def window_state_path() -> Path:
    return app_data_dir() / "window.json"


def load_window_state(path: Path | None = None) -> dict | None:
    path = path or window_state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save_window_state(state: dict, path: Path | None = None) -> None:
    path = path or window_state_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        log.warning("창 크기·위치를 저장하지 못했다: %s", path)


def _int(value, default: int | None) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def initial_geometry(saved, screen: tuple[int, int, int, int]) -> dict:
    """저장된 창 크기·위치를 되살린다. 모니터를 뗀 뒤처럼 화면 밖이면 위치만 버리고 가운데에 띄운다."""
    saved = saved if isinstance(saved, dict) else {}
    width = max(MIN_SIZE[0], _int(saved.get("width"), DEFAULT_SIZE[0]))
    height = max(MIN_SIZE[1], _int(saved.get("height"), DEFAULT_SIZE[1]))
    geo = {"width": width, "height": height, "maximized": bool(saved.get("maximized", False))}
    x, y = _int(saved.get("x"), None), _int(saved.get("y"), None)
    sx, sy, sw, sh = screen
    if (
        x is not None and y is not None
        and x + width - _MIN_VISIBLE >= sx and x + _MIN_VISIBLE <= sx + sw
        and y >= sy and y + _MIN_VISIBLE <= sy + sh
    ):
        geo["x"], geo["y"] = x, y
    return geo


def _allow_foreground(pid: int) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(pid)


def allow_any_foreground() -> None:
    """두 번째로 실행된 프로세스(사용자가 방금 누른 쪽)가 떠 있는 창이 앞으로 나올 수 있게 허락한다."""
    _allow_foreground(ASFW_ANY)


def _spawn(cmd: list[str]):
    return subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        encoding="utf-8",
        creationflags=child_flags(),
    )


def _virtual_screen() -> tuple[int, int, int, int]:
    if sys.platform != "win32":
        return (0, 0, 1 << 16, 1 << 16)
    import ctypes

    metric = ctypes.windll.user32.GetSystemMetrics
    return (metric(76), metric(77), metric(78), metric(79))


def find_own_window(pid: int) -> int | None:
    """이 프로세스의 보이는 최상위 창(전용 창) 핸들."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(visit, 0)
    return found[0] if found else None


def bring_to_front(hwnd: int) -> None:
    import ctypes

    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if not user32.SetForegroundWindow(hwnd):
        user32.FlashWindow(hwnd, True)


def _std_stream(name: str, fd: int, mode: str):
    """콘솔 없는 빌드본에서는 sys.stdin/stdout 이 None 일 수 있어 넘겨받은 파이프를 직접 연다."""
    stream = getattr(sys, name)
    if stream is not None:
        return stream
    try:
        return open(fd, mode, encoding="utf-8", closefd=False)
    except OSError:
        return None


def _icon_file() -> Path | None:
    path = app_data_dir() / "app.ico"
    try:
        from lumia_briefing_room import icon

        icon.save_ico(path)
    except Exception:
        log.warning("창 아이콘을 만들지 못했다", exc_info=True)
        return path if path.exists() else None
    return path


def taskbar_app_id(*, frozen: bool | None = None) -> str | None:
    """소스로 띄운 창은 python.exe 라서 작업표시줄에 파이썬 아이콘이 뜬다 - 앱 ID 를 따로 줘야 창 아이콘이 쓰인다.

    빌드본은 exe 에 아이콘이 들어 있고, ID 를 바꾸면 고정해 둔 바로가기와 따로 묶이므로 건드리지 않는다.
    """
    frozen = paths.is_frozen() if frozen is None else frozen
    return None if frozen else "LumiaBriefingRoom.Dev"


def _claim_taskbar_identity() -> None:
    app_id = taskbar_app_id()
    if app_id is None or sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        log.warning("작업표시줄 앱 ID 를 정하지 못했다", exc_info=True)


def _title() -> str:
    return f"{TITLE} ({paths.profile()})" if paths.profile() else TITLE


def _on_ui_thread(window, fn) -> None:
    from System import Func, Type

    window.native.Invoke(Func[Type](fn))


def _follow_page_fullscreen(window) -> None:
    """페이지의 requestFullscreen(F 키·전체화면 버튼)이 창 안에서만이 아니라 화면 전체를 채우게 한다."""
    form = window.native

    def changed(sender, _args) -> None:
        if bool(sender.ContainsFullScreenElement) != bool(form.is_fullscreen):
            form.toggle_fullscreen()

    def hook() -> None:
        form.browser.webview.CoreWebView2.ContainsFullScreenElementChanged += changed

    _on_ui_thread(window, hook)


def _current_geometry(window) -> dict | None:
    form = window.native
    if form is None or getattr(form, "is_fullscreen", False):
        return None
    state = str(form.WindowState)
    bounds = form.Bounds if state == "Normal" else form.RestoreBounds
    scale = form._scale or 1.0
    return {
        "x": int(bounds.X / scale),
        "y": int(bounds.Y / scale),
        "width": int(bounds.Width / scale),
        "height": int(bounds.Height / scale),
        "maximized": state == "Maximized",
    }


def run_window(url: str) -> int:
    """창 프로세스 본체. 창이 한 번이라도 페이지를 띄웠으면 0, 띄우지 못했으면 EXIT_FAILED."""
    import os

    commands = _std_stream("stdin", 0, "r")
    reply = _std_stream("stdout", 1, "w")
    try:
        import webview
        from webview.platforms import winforms
    except Exception:
        log.exception("pywebview 를 불러오지 못했다")
        return EXIT_FAILED
    if not winforms.is_chromium:
        log.warning("WebView2 런타임을 찾지 못했다 - 전용 창 대신 기본 브라우저를 쓴다")
        return EXIT_FAILED

    webview.settings["ALLOW_DOWNLOADS"] = True
    _claim_taskbar_identity()
    geometry = initial_geometry(load_window_state(), _virtual_screen())
    window = webview.create_window(
        _title(),
        url,
        width=geometry["width"],
        height=geometry["height"],
        x=geometry.get("x"),
        y=geometry.get("y"),
        maximized=geometry["maximized"],
        min_size=MIN_SIZE,
        background_color=BACKGROUND,
    )
    ready = threading.Event()
    failed = threading.Event()

    def on_loaded() -> None:
        if ready.is_set():
            return
        ready.set()
        try:
            _follow_page_fullscreen(window)
        except Exception:
            log.warning("전체화면 연동을 걸지 못했다", exc_info=True)
        if reply is not None:
            try:
                reply.write(READY + "\n")
                reply.flush()
            except (OSError, ValueError):
                pass

    def on_closing() -> None:
        try:
            state = _current_geometry(window)
        except Exception:
            log.warning("창 크기·위치를 읽지 못했다", exc_info=True)
            return
        if state:
            save_window_state(state)

    def watchdog() -> None:
        if not ready.wait(CHILD_READY_TIMEOUT_SEC):
            log.warning("WebView2 가 %.0f초 안에 페이지를 띄우지 못했다", CHILD_READY_TIMEOUT_SEC)
            failed.set()
            window.destroy()

    def listen() -> None:
        threading.Thread(target=watchdog, daemon=True).start()
        if commands is None:
            return
        try:
            for line in commands:
                command = parse_command(line)
                if command is None:
                    continue
                name, target = command
                if name == "quit":
                    break
                hwnd = find_own_window(os.getpid())
                if hwnd:
                    bring_to_front(hwnd)
                if should_navigate(target, window.get_current_url()):
                    window.load_url(target)
        except (OSError, ValueError):
            pass
        window.destroy()

    window.events.loaded += on_loaded
    window.events.closing += on_closing
    icon = _icon_file()
    try:
        webview.start(
            listen,
            gui="edgechromium",
            private_mode=False,
            storage_path=str(storage_dir()),
            icon=str(icon) if icon else None,
        )
    except Exception:
        log.exception("전용 창을 띄우지 못했다")
        return EXIT_FAILED
    return 0 if ready.is_set() and not failed.is_set() else EXIT_FAILED


class UiWindowLauncher:
    """트레이 쪽: 창 프로세스를 하나만 두고, 이미 있으면 앞으로 부른다. 못 띄우면 이번 실행 동안은 브라우저로 연다."""

    def __init__(
        self,
        *,
        shell: Callable[[], str] = lambda: "webview",
        open_browser: Callable[[str], object] = webbrowser.open,
        spawn: Callable[[list[str]], object] = _spawn,
        allow_foreground: Callable[[int], None] = _allow_foreground,
        ready_timeout: float = READY_TIMEOUT_SEC,
    ):
        self._shell = shell
        self._open_browser = open_browser
        self._spawn = spawn
        self._allow_foreground = allow_foreground
        self._ready_timeout = ready_timeout
        self._lock = threading.Lock()
        self._proc = None
        self._broken = False
        self._watch: threading.Thread | None = None

    def open(self, url: str) -> None:
        with self._lock:
            proc = self._proc
            alive = proc is not None and proc.poll() is None
            action = decide(self._shell(), broken=self._broken, alive=alive)
            if action == "focus" and self._send(proc, f"show {url}"):
                return
            if action != "browser":
                if self._start(url):
                    return
        self.open_in_browser(url)

    def open_in_browser(self, url: str) -> None:
        self._open_browser(url)

    def wait_watch(self, timeout: float | None = None) -> None:
        watch = self._watch
        if watch is not None:
            watch.join(timeout)

    def close(self, timeout: float = QUIT_WAIT_SEC) -> None:
        """앱 종료 때 창도 닫는다 — 업데이트 설치기가 파일을 바꾸기 전에 창 프로세스가 남아 있으면 안 된다."""
        with self._lock:
            proc, self._proc = self._proc, None
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.stdin.write("quit\n")
            proc.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            proc.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            log.warning("창 프로세스가 닫히지 않아 강제로 끝낸다")
            proc.kill()

    def _send(self, proc, line: str) -> bool:
        try:
            self._allow_foreground(proc.pid)
            proc.stdin.write(line + "\n")
            proc.stdin.flush()
            return True
        except (OSError, ValueError):
            log.info("창 프로세스와 연결이 끊겨 새로 띄운다")
            return False

    def _start(self, url: str) -> bool:
        try:
            proc = self._spawn(child_command(url))
        except OSError:
            log.exception("전용 창 프로세스를 띄우지 못했다 - 기본 브라우저로 연다")
            self._broken = True
            return False
        self._proc = proc
        try:
            self._allow_foreground(proc.pid)
        except Exception:
            pass
        self._watch = threading.Thread(target=self._watch_ready, args=(proc, url), daemon=True, name="ui-window-watch")
        self._watch.start()
        return True

    def _watch_ready(self, proc, url: str) -> None:
        ready = threading.Event()

        def read() -> None:
            try:
                for line in proc.stdout:
                    if line.strip() == READY:
                        ready.set()
                        return
            except (OSError, ValueError):
                pass

        reader = threading.Thread(target=read, daemon=True, name="ui-window-ready")
        reader.start()
        reader.join(self._ready_timeout)
        if ready.is_set():
            return
        if reader.is_alive():
            log.warning("전용 창이 %.0f초 안에 뜨지 않았다 - 끝내고 기본 브라우저로 연다", self._ready_timeout)
            proc.kill()
        else:
            try:
                code = proc.wait(timeout=QUIT_WAIT_SEC)
            except subprocess.TimeoutExpired:
                code = None
            if code == 0:
                return
            log.warning("전용 창 프로세스가 화면을 띄우기 전에 끝났다(종료 코드 %s) - 기본 브라우저로 연다", code)
        with self._lock:
            self._broken = True
            if self._proc is proc:
                self._proc = None
        self._open_browser(url)
