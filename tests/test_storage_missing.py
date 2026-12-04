"""외장 드라이브를 뽑아 저장 폴더가 통째로 안 보일 때: 안내를 띄우고, 어떤 자동 경로도 "게임이 지워졌다"로 읽어 지우거나 고쳐 쓰지 않는다."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lumia_briefing_room.api.app import create_app
from lumia_briefing_room.config import AUTO_ARCHIVE_FOLDER, Config, PathsConfig, RetentionConfig, resolve_paths, save_config
from lumia_briefing_room.pipeline import disk_alert, storage_budget
from lumia_briefing_room.pipeline.notices import NoticeCenter, notices
from lumia_briefing_room.pipeline.storage_presence import missing_storage
from test_storage_budget import NOW, UNIT, gb, make_clip, make_game


@pytest.fixture
def gone() -> Path:
    """이 PC 에 없는 드라이브(뽑힌 외장 드라이브와 같다)."""
    for letter in "ZYXWVUTSRQPONMLKJIHG":
        root = Path(f"{letter}:\\")
        if not root.exists():
            return root
    pytest.skip("비어 있는 드라이브 문자가 없다")


def files_under(folder: Path) -> dict[str, bytes]:
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def test_missing_drive_is_reported_with_the_full_video_folder(gone, tmp_path):
    assert missing_storage(PathsConfig(root=gone / "Lumia")) == gone / "Lumia" / "full_video"
    assert missing_storage(PathsConfig(root=tmp_path / "store", full_videos=gone / "fv")) == gone / "fv"
    assert missing_storage(PathsConfig(clips=tmp_path / "clips", games=gone / "games")) == gone / "games"


def test_a_folder_not_created_yet_on_a_present_drive_is_not_missing(tmp_path):
    assert missing_storage(PathsConfig(root=tmp_path / "not" / "yet")) is None
    assert missing_storage(PathsConfig(clips=tmp_path / "c", vod_clips=tmp_path / "v", games=tmp_path / "g")) is None


def test_notice_names_the_path_and_goes_away_when_the_drive_is_back(gone, tmp_path):
    center = NoticeCenter()
    assert disk_alert.check_and_notify(Config(paths=PathsConfig(root=gone / "Lumia")), center) is None
    (notice,) = center.list()
    assert notice["kind"] == disk_alert.STORAGE_MISSING
    assert notice["title"] == "풀영상 드라이브를 찾을 수 없습니다"
    assert str(gone / "Lumia" / "full_video") in notice["message"]

    disk_alert.check_and_notify(Config(paths=PathsConfig(root=tmp_path / "store", min_free_gb=0)), center)
    assert all(n["kind"] != disk_alert.STORAGE_MISSING for n in center.list())


def _pinned_world(tmp_path, full_videos: Path):
    cfg = Config(
        paths=PathsConfig(root=tmp_path / "store", full_videos=full_videos, temp=tmp_path / "tmp"),
        retention=RetentionConfig(auto_clean_enabled=True, max_total_gb=gb(1)),
    )
    return cfg


def test_auto_cleanup_keeps_a_pinned_games_clips_while_the_drive_is_present(tmp_path):
    cfg = _pinned_world(tmp_path, tmp_path / "fv")
    make_game(cfg, 10, full=0, pinned=True, clips=[("pinned_a", AUTO_ARCHIVE_FOLDER, UNIT * 2)])
    assert storage_budget.run(cfg, now=NOW).clips_to_delete == []


def test_auto_cleanup_does_nothing_while_the_full_video_drive_is_unplugged(gone, tmp_path):
    """풀영상 드라이브만 빠지면 게임 기록(고정·보호 태그·보존)을 못 읽어, 고정한 게임의 `자동 보관` 클립이 주인 없는 클립처럼 지워질 뻔했다."""
    present = _pinned_world(tmp_path, tmp_path / "fv")
    make_game(present, 10, full=0, pinned=True, clips=[("pinned_a", AUTO_ARCHIVE_FOLDER, UNIT * 2)])
    unplugged = _pinned_world(tmp_path, gone / "fv")
    resolved = resolve_paths(unplugged.paths)
    before = files_under(resolved.clips_root), files_under(resolved.library_steam.parent)

    result = storage_budget.run(unplugged, now=NOW)

    assert result.to_delete == [] and result.clips_to_delete == []
    assert storage_budget.plan(unplugged, now=NOW).clips_to_delete == []
    assert storage_budget.preview(unplugged) == {}
    assert (files_under(resolved.clips_root), files_under(resolved.library_steam.parent)) == before


def test_auto_cleanup_does_nothing_while_the_whole_storage_drive_is_unplugged(gone, tmp_path):
    present = Config(paths=PathsConfig(root=tmp_path / "store"),
                     retention=RetentionConfig(auto_clean_enabled=True, max_total_gb=gb(1)))
    make_clip(present, "old_a", AUTO_ARCHIVE_FOLDER, UNIT * 2, match_start=NOW)
    library = resolve_paths(present.paths).library_steam
    unplugged = Config(paths=PathsConfig(root=gone / "Lumia"), retention=present.retention)
    before = files_under(library)

    assert storage_budget.run(unplugged, now=NOW).clips_to_delete == []
    assert files_under(library) == before


@pytest.fixture
def unplugged_app(gone, tmp_path):
    """옛 버전 클립 정보(library, 앱 데이터 = C:)는 그대로 있고 저장 폴더 드라이브만 빠진 앱."""
    cfg = Config(paths=PathsConfig(root=gone / "Lumia"))
    path = tmp_path / "config.json"
    save_config(cfg, path)
    library = resolve_paths(cfg.paths).library_steam
    library.mkdir(parents=True)
    (library / "20260928_160025_01.json").write_text(json.dumps({
        "title": "옛 클립", "sessionDir": "bg_1049590_20260928_160000", "matchStartUtc": "2026-09-28T16:00:25Z",
        "tags": ["kill"],
    }), encoding="utf-8")
    notices.clear(disk_alert.STORAGE_MISSING)
    yield TestClient(create_app(cfg, config_path=path)), cfg, library
    notices.clear(disk_alert.STORAGE_MISSING)


def test_game_list_says_the_drive_is_missing_instead_of_an_empty_list(unplugged_app, gone):
    client, _, _ = unplugged_app
    body = client.get("/api/games").json()
    assert body["games"] == []
    assert body["storageMissing"] == str(gone / "Lumia" / "full_video")
    assert any(n["kind"] == disk_alert.STORAGE_MISSING for n in client.get("/api/notices").json()["notices"])


def test_unreachable_storage_never_touches_the_clip_info(unplugged_app):
    client, _, library = unplugged_app
    before = files_under(library)
    for _ in range(2):
        client.get("/api/games")
        client.get("/api/games?source=vod")
        client.get("/api/clips")
        client.post("/api/cleanup", json={"dryRun": False})
    after = files_under(library)
    assert after.keys() == before.keys()
    assert json.loads(after["20260928_160025_01.json"])["title"] == "옛 클립"


def test_legacy_games_are_still_brought_in_once_the_drive_is_back(tmp_path, monkeypatch):
    """드라이브가 없는 동안 목록을 열어도 "이전 버전 게임 통합을 마쳤다"고 기억하지 않는다(다시 꽂으면 그 자리에서 옮긴다)."""
    cfg = Config(paths=PathsConfig(root=tmp_path / "store"))
    path = tmp_path / "config.json"
    save_config(cfg, path)
    library = resolve_paths(cfg.paths).library_steam
    library.mkdir(parents=True)
    (library / "20260928_160025_01.json").write_text(json.dumps({
        "title": "옛 클립", "sessionDir": "bg_1049590_20260928_160000", "matchStartUtc": "2026-09-28T16:00:25Z",
    }), encoding="utf-8")
    client = TestClient(create_app(cfg, config_path=path))
    state = {"gone": tmp_path / "store" / "full_video"}
    monkeypatch.setattr("lumia_briefing_room.api.game_routes.missing_storage", lambda paths: state["gone"])

    assert client.get("/api/games").json()["games"] == []
    assert not resolve_paths(cfg.paths).games_steam.exists()

    state["gone"] = None
    assert [g["key"] for g in client.get("/api/games").json()["games"]] == ["20260928_160025"]
    notices.clear(disk_alert.STORAGE_MISSING)


def test_storage_move_is_refused_while_the_current_drive_is_missing(unplugged_app, tmp_path):
    client, _, _ = unplugged_app
    res = client.post("/api/storage/migrate", json={"root": str(tmp_path / "new")})
    assert res.status_code == 409
    assert "찾을 수 없" in res.json()["detail"]
    assert client.get("/api/config").json()["paths"]["root"] != str(tmp_path / "new")
