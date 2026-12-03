import struct
from pathlib import Path

import pytest

from lumia_briefing_room import clipboard_files
from lumia_briefing_room.clipboard_files import build_drop_effect, build_dropfiles

NUL = chr(0)


def parse(buf: bytes):
    offset, x, y, nc, wide = struct.unpack_from("<IiiII", buf, 0)
    body = buf[offset:].decode("utf-16-le")
    return offset, x, y, nc, wide, body


def test_dropfiles_header_is_20_bytes_wide_chars_and_zero_point():
    buf = build_dropfiles([r"C:\clips\a.mp4"])
    offset, x, y, nc, wide, _ = parse(buf)
    assert (offset, x, y, nc, wide) == (20, 0, 0, 0, 1)


def test_dropfiles_lists_paths_nul_separated_and_double_nul_terminated():
    buf = build_dropfiles([r"C:\x\한글 클립.mp4", Path(r"D:\y.mp4")])
    body = parse(buf)[5]
    assert body == r"C:\x\한글 클립.mp4" + NUL + r"D:\y.mp4" + NUL + NUL
    assert buf.endswith(bytes(4))
    assert (len(buf) - 20) % 2 == 0


def test_dropfiles_rejects_empty_list_and_embedded_nul():
    with pytest.raises(ValueError):
        build_dropfiles([])
    with pytest.raises(ValueError):
        build_dropfiles(["a" + NUL + "b.mp4"])


def test_drop_effect_is_copy_dword():
    assert build_drop_effect() == struct.pack("<I", 1)


def test_copy_files_refuses_on_non_windows(monkeypatch):
    monkeypatch.setattr(clipboard_files.sys, "platform", "linux")
    with pytest.raises(OSError):
        clipboard_files.copy_files([r"C:\a.mp4"])
