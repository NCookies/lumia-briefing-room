"""소스로 띄운 앱(run.bat)이 Windows 에 python.exe 가 아니라 이 앱으로 보이게 한다.

프로세스가 python.exe 면 작업표시줄은 파이썬 아이콘으로 묶고, 알림은 "Python" 이름과 Windows 가 그 이름으로 기억해 둔
옛 아이콘으로 뜬다. 앱 ID 를 따로 정하고 이름·아이콘을 등록하면 둘 다 이 앱의 것으로 나온다.
빌드본은 exe 에 이름과 아이콘이 들어 있고, ID 를 바꾸면 고정해 둔 바로가기·알림 설정과 어긋나므로 건드리지 않는다.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path

from lumia_briefing_room import paths

log = logging.getLogger(__name__)

DEV_APP_ID = "LumiaBriefingRoom.Dev"
DISPLAY_NAME = "루미아 브리핑룸"


def app_id(*, frozen: bool | None = None) -> str | None:
    frozen = paths.is_frozen() if frozen is None else frozen
    return None if frozen else DEV_APP_ID


def registration(icon: Path | None) -> dict[str, str]:
    values = {"DisplayName": DISPLAY_NAME}
    if icon is not None:
        values["IconUri"] = str(icon)
    return values


def _register(app_id: str, values: dict[str, str]) -> None:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\AppUserModelId\{app_id}") as key:
        for name, value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)


def _set_process_id(app_id: str) -> None:
    import ctypes

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)


def claim(
    *,
    icon: Path | None = None,
    frozen: bool | None = None,
    register: Callable[[str, dict[str, str]], None] | None = None,
    set_process_id: Callable[[str], None] | None = None,
) -> None:
    """이 프로세스의 앱 ID 를 정한다. `icon` 을 주면 알림에 쓸 이름·아이콘도 등록한다(알림을 띄우는 트레이 프로세스용)."""
    target = app_id(frozen=frozen)
    if target is None:
        return
    if icon is not None:
        try:
            (register or _register)(target, registration(icon))
        except Exception:
            log.warning("알림에 쓸 앱 이름·아이콘을 등록하지 못했다", exc_info=True)
    try:
        (set_process_id or _set_process_id)(target)
    except Exception:
        log.warning("앱 ID 를 정하지 못했다", exc_info=True)
