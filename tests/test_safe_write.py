import errno
import json
import shutil
import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from lumia_briefing_room.pipeline import game_cleanup, safe_write
from lumia_briefing_room.pipeline.game_store import write_game_json
from lumia_briefing_room.pipeline.orchestrator import _copy_game_asset
from lumia_briefing_room.pipeline.portrait_scan import save_portrait_image
from lumia_briefing_room.pipeline.result_scan import save_result_image


def _disk_full(*_args, **_kwargs):
    raise OSError(errno.ENOSPC, "No space left on device")


@pytest.fixture
def full_disk_text(monkeypatch):
    real = Path.write_text

    def write_text(self, data, *args, **kwargs):
        real(self, "", *args, **kwargs)
        _disk_full()

    monkeypatch.setattr(Path, "write_text", write_text)


@pytest.fixture
def full_disk_image(monkeypatch):
    def save(self, fp, *args, **kwargs):
        Path(fp).write_bytes(b"")
        _disk_full()

    monkeypatch.setattr(Image.Image, "save", save)


def test_a_failed_game_json_write_leaves_no_empty_tmp_and_keeps_the_old_record(tmp_path, full_disk_text):
    (tmp_path / "game.json").write_bytes(json.dumps({"key": "old"}).encode())
    with pytest.raises(OSError):
        write_game_json(tmp_path, {"key": "new"})
    assert sorted(p.name for p in tmp_path.iterdir()) == ["game.json"]
    assert json.loads((tmp_path / "game.json").read_bytes()) == {"key": "old"}


def test_a_failed_full_video_mark_leaves_no_empty_tmp(tmp_path, full_disk_text):
    (tmp_path / "game.json").write_bytes(json.dumps({"fullVideo": {"file": "full.mp4"}}).encode())
    (tmp_path / "full.mp4").write_bytes(b"v")
    with pytest.raises(OSError):
        game_cleanup.delete_full_video(tmp_path, mode="permanent")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["game.json"]


def test_a_failed_result_image_save_leaves_no_empty_jpg(tmp_path, full_disk_image):
    with pytest.raises(OSError):
        save_result_image(np.zeros((72, 128, 3), dtype=np.uint8), tmp_path / "result.jpg")
    assert list(tmp_path.iterdir()) == []


def test_a_failed_portrait_save_leaves_no_empty_jpg(tmp_path, full_disk_image):
    with pytest.raises(OSError):
        save_portrait_image(np.zeros((40, 30, 3), dtype=np.uint8), tmp_path / "p.jpg")
    assert list(tmp_path.iterdir()) == []


def test_images_still_save_as_jpeg(tmp_path):
    save_result_image(np.zeros((72, 128, 3), dtype=np.uint8), tmp_path / "result.jpg")
    save_portrait_image(np.zeros((40, 30, 3), dtype=np.uint8), tmp_path / "p.jpg")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["p.jpg", "result.jpg"]
    assert Image.open(tmp_path / "result.jpg").format == "JPEG"
    assert Image.open(tmp_path / "result.jpg").width == 1280


def test_a_failed_asset_copy_leaves_no_partial_file(tmp_path, monkeypatch):
    src = tmp_path / "src.jpg"
    src.write_bytes(b"x" * 100)
    dest = tmp_path / "out" / "result.jpg"
    dest.parent.mkdir()

    def copy2(_src, dst):
        Path(dst).write_bytes(b"")
        _disk_full()

    monkeypatch.setattr(shutil, "copy2", copy2)
    assert _copy_game_asset(src, dest) is None
    assert not dest.exists()


def test_a_game_json_write_waits_while_another_request_is_reading_it(tmp_path):
    (tmp_path / "game.json").write_bytes(json.dumps({"key": "old"}).encode())
    reader = open(tmp_path / "game.json", "rb")
    threading.Timer(0.3, reader.close).start()
    write_game_json(tmp_path, {"key": "new"})
    assert json.loads((tmp_path / "game.json").read_bytes()) == {"key": "new"}
    assert sorted(p.name for p in tmp_path.iterdir()) == ["game.json"]


def test_a_game_json_that_stays_locked_fails_and_keeps_the_old_record(tmp_path, monkeypatch):
    (tmp_path / "game.json").write_bytes(json.dumps({"key": "old"}).encode())
    calls = []

    def locked(src, dst):
        calls.append(dst)
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(safe_write.os, "replace", locked)
    monkeypatch.setattr(safe_write, "REPLACE_RETRY_DELAY_SEC", 0)
    with pytest.raises(PermissionError):
        write_game_json(tmp_path, {"key": "new"})
    assert len(calls) == safe_write.REPLACE_RETRY_ATTEMPTS
    assert sorted(p.name for p in tmp_path.iterdir()) == ["game.json"]
    assert json.loads((tmp_path / "game.json").read_bytes()) == {"key": "old"}
