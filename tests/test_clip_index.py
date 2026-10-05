import os
from pathlib import Path

from lumia_briefing_room.api import clip_index
from lumia_briefing_room.config import Config, PathsConfig, resolve_paths
from lumia_briefing_room.pipeline import clip_files as cf
from test_clip_links import put_meta, put_video


def make_cfg(tmp_path, monkeypatch) -> Config:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    return Config(paths=PathsConfig(root=tmp_path / "store", temp=tmp_path / "tmp"))


def touch(path: Path, mtime: float) -> Path:
    os.utime(path, (mtime, mtime))
    return path


def test_only_the_newest_unknown_video_per_folder_is_fingerprinted(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, monkeypatch)
    root = resolve_paths(cfg.paths).clips_root
    old = touch(put_video(root / "아야" / "old.mp4", content=b"old" * 50), 1000)
    mid = touch(put_video(root / "아야" / "mid.mp4", content=b"mid" * 50), 2000)
    new = touch(put_video(root / "아야" / "new.mp4", content=b"new" * 50), 3000)
    seen = []
    real = cf.content_fingerprint
    counting = lambda p: (seen.append(p.name), real(p))[1]  # noqa: E731
    monkeypatch.setattr(cf, "content_fingerprint", counting)
    monkeypatch.setattr(clip_index, "content_fingerprint", counting)
    ids = clip_index.newest_clip_ids(cfg, {"아야": [old, mid, new], "빈 곳": []})
    assert ids == {"아야": f"x_{real(new)}", "빈 곳": None}
    assert seen == ["new.mp4"]


def test_a_known_clip_wins_over_an_older_unknown_video(tmp_path, monkeypatch):
    cfg = make_cfg(tmp_path, monkeypatch)
    resolved = resolve_paths(cfg.paths)
    unknown = touch(put_video(resolved.clips_root / "아야" / "obs.mp4", content=b"obs" * 50), 1000)
    known = put_video(resolved.clips_root / "아야" / "a.mp4", uid="U1")
    put_meta(resolved.library_steam, "a", clipUid="U1")
    ids = clip_index.newest_clip_ids(cfg, {"아야": [unknown, known]})
    assert ids == {"아야": "a"}
