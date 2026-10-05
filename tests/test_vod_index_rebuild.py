import json
import os
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lumia_briefing_room.api import vods as vods_module
from lumia_briefing_room.api.app import create_app
from lumia_briefing_room.api.clip_uid_startup import backfill_clip_uids_locked
from lumia_briefing_room.config import Config, PathsConfig, resolve_paths, save_config
from lumia_briefing_room.pipeline.vod_index_rebuild import rebuild_missing_indexes, remember_file_mtimes
from lumia_briefing_room.pipeline.vod_store import load_index, save_index

VID = "eefd4a19bac1"
SOURCE = r"H:\gone\하이용가리.mp4"


def write_game(games_dir: Path, n: int, *, vid: str = VID, **extra) -> str:
    key = f"vod_{vid}_g{n:02d}"
    folder = games_dir / key
    folder.mkdir(parents=True)
    (folder / "full.mp4").write_bytes(b"x")
    game = {
        "gameKey": key, "source": "vod", "vodId": vid, "vodFile": SOURCE, "streamer": "", "vodGameIndex": n,
        "vodStartSec": 100.0 * n, "vodEndSec": 100.0 * n + 60, "gameMode": "battle_royale",
        "sourceWidth": 1920, "sourceHeight": 1080, "matchKills": 6, "matchAssists": 4,
        "matchResult": {"matchType": "rank", "placement": 2, "tk": 13, "imagePath": "result.jpg"},
        "fullVideo": {"path": "full.mp4", "sizeBytes": 1, "durationSec": 50.0, "offsetSec": 100.0 * n - 10},
        "candidates": [{"id": f"{key}_000010", "user": {"savedClipId": f"{key}_000010"}}, {"id": f"{key}_x", "user": {}}],
        "userCandidates": [{"id": f"{key}_u", "user": {"savedClipId": f"{key}_000999"}}],
        **extra,
    }
    (folder / "game.json").write_text(json.dumps(game, ensure_ascii=False), encoding="utf-8")
    return key


def test_a_missing_index_is_rebuilt_from_the_game_records(tmp_path):
    games, lib = tmp_path / "games", tmp_path / "lib"
    write_game(games, 2)
    write_game(games, 1)
    assert rebuild_missing_indexes(lib, games) == [VID]
    index = load_index(lib, VID)
    assert index["id"] == VID and index["path"] == SOURCE and index["status"] == "done"
    assert (index["width"], index["height"], index["streamer"]) == (1920, 1080, None)
    assert [g["index"] for g in index["games"]] == [1, 2]
    first = index["games"][0]
    assert (first["gameKey"], first["startSec"], first["endSec"]) == (f"vod_{VID}_g01", 100.0, 160.0)
    assert (first["fullStartSec"], first["fullEndSec"], first["fullVideo"]) == (90.0, 140.0, True)
    assert (first["kFinal"], first["aFinal"], first["gameMode"]) == (6, 4, "battle_royale")
    assert first["clipIds"] == [f"vod_{VID}_g01_000010", f"vod_{VID}_g01_000999"]
    assert first["result"]["placement"] == 2 and first["result"]["imagePath"] is None
    assert index["clips"] == sorted(c for g in index["games"] for c in g["clipIds"])


def test_the_streamer_name_kept_in_the_game_record_comes_back(tmp_path):
    games, lib = tmp_path / "games", tmp_path / "lib"
    write_game(games, 1, streamer="이름")
    rebuild_missing_indexes(lib, games)
    assert load_index(lib, VID)["streamer"] == "이름"


def test_an_existing_index_and_games_without_a_video_id_are_left_alone(tmp_path):
    games, lib = tmp_path / "games", tmp_path / "lib"
    write_game(games, 1)
    save_index(lib, {"id": VID, "path": "kept.mp4", "status": "done", "games": [], "clips": []})
    steam = games / "20261002_145936"
    steam.mkdir()
    (steam / "game.json").write_text(json.dumps({"gameKey": "20261002_145936", "source": "steam"}), encoding="utf-8")
    assert rebuild_missing_indexes(lib, games) == []
    assert load_index(lib, VID)["path"] == "kept.mp4"
    assert not (lib / ".vods" / "None.json").exists()


def test_rebuilding_twice_changes_nothing(tmp_path):
    games, lib = tmp_path / "games", tmp_path / "lib"
    write_game(games, 1)
    rebuild_missing_indexes(lib, games)
    assert rebuild_missing_indexes(lib, games) == []


def test_the_source_file_modified_time_is_remembered_once(tmp_path):
    lib, video = tmp_path / "lib", tmp_path / "v.mp4"
    video.write_bytes(b"x")
    stamp = datetime(2026, 9, 27, 15, 0).timestamp()
    os.utime(video, (stamp, stamp))
    save_index(lib, {"id": "a" * 12, "path": str(video), "status": "done", "games": [], "clips": []})
    save_index(lib, {"id": "b" * 12, "path": str(tmp_path / "gone.mp4"), "status": "done", "games": [], "clips": []})
    assert remember_file_mtimes(lib) == 1
    assert load_index(lib, "a" * 12)["fileMtime"] == stamp
    assert "fileMtime" not in load_index(lib, "b" * 12)
    assert remember_file_mtimes(lib) == 0


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(vods_module, "discover_ffmpeg", lambda: tmp_path / "ffmpeg.exe")
    monkeypatch.setattr(vods_module, "_probe_info", lambda path, ffmpeg: None)
    cfg = Config(paths=PathsConfig(root=tmp_path / "store", temp=tmp_path / "tmp"))
    config_path = tmp_path / "config.json"
    save_config(cfg, config_path)
    return TestClient(create_app(cfg, config_path=config_path)), resolve_paths(cfg.paths), tmp_path


def listed(client):
    return {v["id"]: v for v in client.get("/api/vods").json()}


def test_a_lost_index_comes_back_at_startup_with_name_and_editable_date_and_streamer(env):
    client, resolved, _ = env
    write_game(resolved.games_vod, 1)
    assert VID not in listed(client)
    backfill_clip_uids_locked(client.app)
    entry = listed(client)[VID]
    assert entry["name"] == "하이용가리.mp4" and entry["exists"] is False and entry["canReanalyzeFromFullVideos"] is True
    assert client.patch(f"/api/vods/{VID}", json={"date": "2026-09-30", "streamer": "스트리머"}).status_code == 200
    entry = listed(client)[VID]
    assert (entry["videoDate"], entry["streamer"]) == ("2026-09-30", "스트리머")


def test_the_date_survives_the_source_file_being_deleted(env):
    client, resolved, tmp_path = env
    video = tmp_path / "videos" / "a.mp4"
    video.parent.mkdir()
    video.write_bytes(b"x")
    stamp = datetime(2026, 9, 27, 15, 0).timestamp()
    os.utime(video, (stamp, stamp))
    save_index(resolved.library_vod, {"id": "c" * 12, "path": str(video), "status": "done", "games": [], "clips": []})
    backfill_clip_uids_locked(client.app)
    video.unlink()
    assert listed(client)["c" * 12]["videoDate"] == "2026-09-27"
