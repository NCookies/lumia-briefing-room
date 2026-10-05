import os

from lumia_briefing_room.api import unknown_clips
from lumia_briefing_room.pipeline import clip_files as cf
from lumia_briefing_room.pipeline import mp4_tags
from lumia_briefing_room.pipeline.path_cache import cache
from tests_helpers_mp4 import mp4_with_comment


def restart(file):
    cache.configure(None)
    cache.configure(file)


def test_values_survive_a_restart_and_none_is_a_valid_value(tmp_path):
    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(b"abc")
    stat = video.stat()
    cache.configure(file)
    cache.put("uid", video, stat, None)
    cache.put("fp", video, stat, "abc123")
    cache.flush()
    restart(file)
    assert cache.get("uid", video, stat) == (True, None)
    assert cache.get("fp", video, stat) == (True, "abc123")
    assert cache.get("dur", video, stat) == (False, None)


def test_an_entry_is_stale_once_the_file_size_or_time_changes(tmp_path):
    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(b"abc")
    cache.configure(file)
    cache.put("fp", video, video.stat(), "old")
    cache.flush()
    restart(file)
    video.write_bytes(b"abcd")
    assert cache.get("fp", video, video.stat()) == (False, None)
    video.write_bytes(b"abc")
    os.utime(video, (1000, 1000))
    assert cache.get("fp", video, video.stat()) == (False, None)


def test_a_broken_or_foreign_cache_file_is_ignored(tmp_path):
    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(b"abc")
    for junk in ("{not json", "[]", '{"version": 999, "entries": {"fp": {}}}'):
        file.write_text(junk, encoding="utf-8")
        cache.configure(file)
        assert cache.get("fp", video, video.stat()) == (False, None)


def test_flush_writes_only_when_something_changed(tmp_path):
    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(b"abc")
    cache.configure(file)
    cache.flush()
    assert not file.exists()
    cache.put("fp", video, video.stat(), "x")
    cache.flush()
    stamp = file.stat().st_mtime_ns
    cache.flush()
    assert file.stat().st_mtime_ns == stamp


def test_without_a_file_the_cache_stays_in_memory(tmp_path):
    video = tmp_path / "a.mp4"
    video.write_bytes(b"abc")
    cache.configure(None)
    cache.put("fp", video, video.stat(), "x")
    cache.flush()
    assert cache.get("fp", video, video.stat()) == (True, "x")
    assert list(tmp_path.glob("*.json")) == []


def test_clip_uid_is_not_read_from_the_video_again_after_a_restart(tmp_path, monkeypatch):
    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(mp4_with_comment("lumia:clipUid=one"))
    cache.configure(file)
    assert mp4_tags.read_clip_uid(video) == "one"
    cache.flush()
    restart(file)
    monkeypatch.setattr(mp4_tags, "_parse_uid", lambda path: (_ for _ in ()).throw(AssertionError("읽으면 안 된다")))
    assert mp4_tags.read_clip_uid(video) == "one"


def test_fingerprint_is_not_computed_again_after_a_restart(tmp_path, monkeypatch):
    from lumia_briefing_room.pipeline import vod_store

    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(b"content" * 100)
    cache.configure(file)
    first = cf.content_fingerprint(video)
    cache.flush()
    restart(file)
    monkeypatch.setattr(vod_store, "vod_id", lambda path: (_ for _ in ()).throw(AssertionError("읽으면 안 된다")))
    assert cf.content_fingerprint(video) == first


def test_the_server_keeps_the_cache_file_next_to_the_library(tmp_path):
    from lumia_briefing_room.cli.serve import build_app
    from lumia_briefing_room.config import Config, PathsConfig, resolve_paths

    cfg = Config(paths=PathsConfig(root=tmp_path / "store", temp=tmp_path / "tmp"))
    build_app(cfg, config_path=tmp_path / "config.json")
    video = tmp_path / "a.mp4"
    video.write_bytes(mp4_with_comment("lumia:clipUid=one"))
    mp4_tags.read_clip_uid(video)
    cache.flush()
    assert (resolve_paths(cfg.paths).library_steam.parent / "path_cache.json").is_file()


def test_duration_is_not_probed_again_after_a_restart(tmp_path, monkeypatch):
    file, video = tmp_path / "cache.json", tmp_path / "a.mp4"
    video.write_bytes(b"x" * 10)
    cache.configure(file)
    monkeypatch.setattr(unknown_clips, "probe_duration", lambda path, ffmpeg: 12.5)
    assert unknown_clips.duration_of(video, tmp_path / "ffmpeg") == 12.5
    cache.flush()
    restart(file)
    monkeypatch.setattr(unknown_clips, "probe_duration", lambda path, ffmpeg: (_ for _ in ()).throw(AssertionError("조사하면 안 된다")))
    assert unknown_clips.duration_of(video, tmp_path / "ffmpeg") == 12.5
