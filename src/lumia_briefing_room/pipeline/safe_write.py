"""디스크가 꽉 차 쓰기가 실패해도 0바이트·반쯤 쓴 파일을 정상 파일처럼 남기지 않는 쓰기. (plan §2-10 실측: `game.json.tmp`·`result.jpg`·초상화가 0바이트로 남았다)"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from pathlib import Path

from PIL import Image


def _replace_from_tmp(path: Path, write: Callable[[Path], None]) -> None:
    tmp = path.with_name(f"{path.name}.tmp")
    try:
        write(tmp)
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def write_text(path: Path, text: str) -> None:
    _replace_from_tmp(path, lambda tmp: tmp.write_text(text, encoding="utf-8"))


def save_image(image: Image.Image, path: Path, **options) -> None:
    fmt = Image.registered_extensions()[path.suffix.lower()]
    _replace_from_tmp(path, lambda tmp: image.save(tmp, format=fmt, **options))


def copy_file(src: Path, dest: Path) -> bool:
    try:
        shutil.copy2(src, dest)
    except OSError:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
        return False
    return True
