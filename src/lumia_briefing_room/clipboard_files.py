"""파일을 윈도우 클립보드에 파일 목록(CF_HDROP)으로 올린다. 탐색기에서 Ctrl+C 한 것과 같아 디스코드·탐색기에서 Ctrl+V 로 붙는다.

브라우저는 파일을 클립보드에 못 올려서 앱 서버가 직접 한다(`native_dialog.py` 와 같은 이유). 다시 인코딩하거나 올리지 않고
경로만 올리므로 영상은 PC 밖으로 나가지 않는다 — 붙여넣는 쪽 프로그램이 원본을 읽는다.
"""

import ctypes
import struct
import sys
import time
from collections.abc import Sequence
from ctypes import wintypes
from pathlib import Path

CF_HDROP = 15
DROPEFFECT_COPY = 1
_GMEM_MOVEABLE = 0x0002
_GMEM_ZEROINIT = 0x0040
_OPEN_RETRIES = 20
_OPEN_RETRY_SEC = 0.05


def build_dropfiles(paths: Sequence[str | Path]) -> bytes:
    """DROPFILES(20바이트: 목록 시작 위치·점 x,y·fNC·fWide=1) 뒤에 UTF-16 경로를 NUL 로 잇고 NUL 하나를 더 붙인다."""
    texts = [str(p) for p in paths]
    if not texts:
        raise ValueError("복사할 파일이 없습니다")
    if any("\0" in t or not t for t in texts):
        raise ValueError("파일 경로가 올바르지 않습니다")
    header = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    return header + ("\0".join(texts) + "\0\0").encode("utf-16-le")


def build_drop_effect(effect: int = DROPEFFECT_COPY) -> bytes:
    return struct.pack("<I", effect)


def _alloc(data: bytes, kernel32) -> int:
    handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE | _GMEM_ZEROINIT, len(data))
    if not handle:
        raise OSError("클립보드용 메모리를 할당하지 못했습니다")
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        kernel32.GlobalFree(handle)
        raise OSError("클립보드용 메모리를 잠그지 못했습니다")
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    return handle


def _bind(kernel32, user32) -> None:
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT


def copy_files(paths: Sequence[str | Path]) -> None:
    """실패하면 OSError. 다른 프로그램이 클립보드를 잡고 있으면 잠깐 다시 시도한다."""
    if sys.platform != "win32":
        raise OSError("클립보드로 복사는 Windows 에서만 됩니다")
    drop = build_dropfiles(paths)
    effect = build_drop_effect()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    _bind(kernel32, user32)

    for attempt in range(_OPEN_RETRIES):
        if user32.OpenClipboard(None):
            break
        time.sleep(_OPEN_RETRY_SEC)
    else:
        raise OSError("다른 프로그램이 클립보드를 쓰고 있어 열지 못했습니다")
    try:
        user32.EmptyClipboard()
        drop_handle = _alloc(drop, kernel32)
        if not user32.SetClipboardData(CF_HDROP, drop_handle):
            kernel32.GlobalFree(drop_handle)
            raise OSError("클립보드에 파일을 올리지 못했습니다")
        effect_handle = _alloc(effect, kernel32)
        if not user32.SetClipboardData(user32.RegisterClipboardFormatW("Preferred DropEffect"), effect_handle):
            kernel32.GlobalFree(effect_handle)
    finally:
        user32.CloseClipboard()
