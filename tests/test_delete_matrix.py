"""삭제 경로 × 데이터 상태 표 (pipeline.md §9 삭제 원칙).

모든 칸이 같은 세 가지를 확인한다: ① 지워지는지(게임 폴더·목록) ② 앱을 다시 켜도 안 돌아오는지(복구 코드 포함) ③ 응답이 성공인지.
새 삭제 경로나 새 복구 코드를 추가하면 이 표에 한 줄을 더한다.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lumia_briefing_room.api import vods as vods_module
from lumia_briefing_room.api.app import create_app
from lumia_briefing_room.config import Config, PathsConfig, resolve_paths, save_config
from lumia_briefing_room.pipeline.game_store import vod_game_key
from lumia_briefing_room.pipeline.legacy_vod_games import migrate_legacy_vod_games
from lumia_briefing_room.pipeline.vod_store import index_path, save_index, vod_id

from tests.test_api_vods import write_cat_clip, write_video


class World:
    def __init__(self, tmp_path: Path, monkeypatch):
        monkeypatch.setattr(vods_module, "discover_ffmpeg", lambda: tmp_path / "ffmpeg.exe")
        monkeypatch.setattr(vods_module, "_probe_info", lambda path, ffmpeg: None)
        self.video = write_video(tmp_path / "videos" / "a.mp4", b"A" * 3000)
        self.cfg = Config(paths=PathsConfig(root=tmp_path / "store", temp=tmp_path / "tmp"))
        self.cfg.vod.sources = [str(tmp_path / "videos")]
        self.cfg.ui.delete_mode = "permanent"
        self.resolved = resolve_paths(self.cfg.paths)
        self.config_path = tmp_path / "config.json"
        save_config(self.cfg, self.config_path)
        self.vid = vod_id(self.video)
        self.client = self.restart()

    def restart(self) -> TestClient:
        """앱을 새로 켠다(설정·저장소는 그대로). 켤 때 도는 복구·이전 코드가 같이 돈다."""
        self.client = TestClient(create_app(self.cfg, config_path=self.config_path))
        return self.client

    def key(self, index: int = 1) -> str:
        return vod_game_key(self.vid, index)

    def folder(self, index: int = 1) -> Path:
        return self.resolved.games_vod / self.key(index)

    def seed(self, *, kept_clip: bool = False, full_video: bool = True, index_lost: bool = False) -> None:
        auto = write_cat_clip(self.resolved, self.vid, 1, 10, "자동 보관")
        clip_ids = [auto]
        if kept_clip:
            clip_ids.append(write_cat_clip(self.resolved, self.vid, 1, 90, "보관함"))
        save_index(self.resolved.library_vod, {
            "id": self.vid, "path": str(self.video), "status": "done", "decodeDone": True, "analyzedSec": 100.0,
            "games": [{"index": 1, "startSec": 0.0, "endSec": 10.0, "result": None, "clipIds": clip_ids},
                      {"index": 2, "startSec": 20.0, "endSec": 30.0, "result": None, "clipIds": []}],
            "clips": clip_ids,
        })
        migrate_legacy_vod_games(self.resolved.library_vod, self.resolved.games_vod)
        for i in (1, 2):
            if full_video:
                (self.folder(i) / "full.mp4").write_bytes(b"f" * 500)
                data = json.loads((self.folder(i) / "game.json").read_text(encoding="utf-8"))
                data["fullVideo"] = {"path": "full.mp4", "sizeBytes": 500, "durationSec": 10.0}
                data["fullVideoError"] = None
                (self.folder(i) / "game.json").write_text(json.dumps(data), encoding="utf-8")
        if index_lost:
            index_path(self.resolved.library_vod, self.vid).unlink()

    def listed(self) -> set[str]:
        return {g["key"] for g in self.client.get("/api/games", params={"source": "vod"}).json()["games"]}


@pytest.fixture
def world(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


STATES = {
    "정상": {},
    "색인 없음": {"index_lost": True},
    "풀영상 없음": {"full_video": False},
    "보관한 클립 있음": {"kept_clip": True},
    "색인 없음+보관 클립": {"index_lost": True, "kept_clip": True},
}


def row_delete(w: World, index: int):
    return w.client.post(f"/api/games/{w.key(index)}/delete", json={"target": "all"})


def vod_game_delete(w: World, index: int):
    return w.client.delete(f"/api/vods/{w.vid}/games/{index}")


def vod_delete_all(w: World, index: int):
    return w.client.delete(f"/api/vods/{w.vid}/clips")


def vod_remove(w: World, index: int):
    return w.client.delete(f"/api/vods/{w.vid}")


PATHS = {
    "게임 행 삭제": (row_delete, {1}),
    "영상 게임 하나 삭제": (vod_game_delete, {1}),
    "영상 전체 삭제": (vod_delete_all, {1, 2}),
    "목록에서 완전히 삭제": (vod_remove, {1, 2}),
}


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("path", PATHS)
def test_user_deletes_vanish_and_never_come_back(world, path, state):
    action, gone = PATHS[path]
    world.seed(**STATES[state])
    assert world.listed() == {world.key(1), world.key(2)}

    response = action(world, 1)
    assert response.status_code == 200, response.text

    for index in (1, 2):
        removed = index in gone
        assert world.folder(index).exists() is not removed, f"{path}/{state}: 게임 {index} 폴더"
        assert (world.key(index) in world.listed()) is not removed, f"{path}/{state}: 게임 {index} 목록"

    world.restart()
    for index in (1, 2):
        assert (world.key(index) in world.listed()) is (index not in gone), f"{path}/{state}: 재시작 뒤 게임 {index}"
    assert migrate_legacy_vod_games(world.resolved.library_vod, world.resolved.games_vod) == []


@pytest.mark.parametrize("path", PATHS)
def test_every_user_delete_records_the_key_so_recovery_code_cannot_revive_it(world, path):
    from lumia_briefing_room.pipeline import deleted_games

    action, gone = PATHS[path]
    world.seed()
    assert action(world, 1).status_code == 200
    assert deleted_games.load(world.resolved.games_vod) == {world.key(i) for i in gone}


def test_analysis_that_makes_the_same_vod_game_again_lifts_the_deleted_mark(world):
    """지웠다고 키를 영영 막지 않는다 - 같은 영상을 다시 분석해 같은 키의 게임이 새로 생기면 목록에 보인다."""
    from lumia_briefing_room.pipeline import deleted_games
    from lumia_briefing_room.pipeline.vod_full_games import write_vod_game

    world.seed()
    assert vod_delete_all(world, 1).status_code == 200
    assert world.key(1) in deleted_games.load(world.resolved.games_vod)

    data = {"schemaVersion": 1, "gameKey": world.key(1), "source": "vod", "vodId": world.vid, "candidates": [], "userCandidates": [], "markers": []}
    write_vod_game(world.folder(1), data)

    assert world.key(1) not in deleted_games.load(world.resolved.games_vod)
    assert world.key(1) in world.listed()


STEAM_KEY = "20260930_002400"


def seed_steam(w: World, *, full_video: bool) -> Path:
    folder = w.resolved.games_steam / STEAM_KEY
    folder.mkdir(parents=True)
    (folder / "result.jpg").write_bytes(b"jpg")
    video = {"path": "full.mp4", "sizeBytes": 1000, "durationSec": 600.0, "offsetSec": 300.0} if full_video else None
    if full_video:
        (folder / "full.mp4").write_bytes(b"0123456789" * 100)
    (folder / "game.json").write_text(json.dumps({
        "gameKey": STEAM_KEY, "matchStartUtc": "2026-09-30T00:24:00Z", "matchEndUtc": "2026-09-30T00:46:00Z",
        "sessionDir": "bg_1", "sessionStartUtc": "2026-09-30T00:00:00Z", "gameMode": "battle_royale",
        "matchResult": {"placement": 1, "imagePath": "result.jpg"}, "portraits": {}, "pinned": False,
        "fullVideo": video, "fullVideoDeletedAt": None if full_video else "2026-10-06T16:27:56Z",
        "candidates": [], "userCandidates": [], "markers": [],
    }), encoding="utf-8")
    return folder


@pytest.mark.parametrize("full_video", [True, False], ids=["풀영상 있음", "풀영상 자동 정리됨"])
def test_steam_row_delete_vanishes_and_never_comes_back(world, full_video):
    from lumia_briefing_room.pipeline.legacy_games import migrate_legacy_games

    folder = seed_steam(world, full_video=full_video)
    steam_keys = lambda: {g["key"] for g in world.client.get("/api/games", params={"source": "steam"}).json()["games"]}
    assert steam_keys() == {STEAM_KEY}

    assert world.client.post(f"/api/games/{STEAM_KEY}/delete", json={"target": "all"}).status_code == 200
    assert not folder.exists() and steam_keys() == set()

    world.restart()
    assert steam_keys() == set()
    assert migrate_legacy_games(world.resolved.clips_steam, world.resolved.games_steam) == []


def test_auto_cleanup_removes_only_auto_archived_clips_and_they_never_come_back(world):
    """자동 정리(용량 한도)가 지운 `자동 보관` 클립은 앱을 다시 켜도(영상 게임 이전 코드 포함) 돌아오지 않고, 보관함 클립·게임 행은 남는다."""
    world.seed(kept_clip=True, full_video=False)
    counts = lambda: {c["name"]: c["clipCount"] for c in world.client.get("/api/categories").json()["categories"]}
    assert counts()["자동 보관"] == 1 and counts()["보관함"] == 1
    world.client.put("/api/config", json={"retention": {"autoCleanEnabled": True, "maxTotalGb": 1e-9}})

    body = world.client.post("/api/cleanup", json={"dryRun": False}).json()

    assert body["autoClips"] == 1 and body["toDelete"] == 0
    assert counts()["자동 보관"] == 0 and counts()["보관함"] == 1
    assert world.listed() == {world.key(1), world.key(2)}
    world.restart()
    assert migrate_legacy_vod_games(world.resolved.library_vod, world.resolved.games_vod) == []
    assert counts()["자동 보관"] == 0 and counts()["보관함"] == 1
    assert world.listed() == {world.key(1), world.key(2)}


def test_a_locked_video_makes_every_vod_delete_answer_409_and_keeps_the_game_listed(world, monkeypatch):
    from lumia_briefing_room.pipeline import delete_helper

    def busy(path):
        raise PermissionError(32, "in use")

    world.seed()
    monkeypatch.setattr(delete_helper, "_unlink_with_retry", busy)
    for action in (vod_game_delete, vod_delete_all, vod_remove, row_delete):
        assert action(world, 1).status_code == 409
    assert world.key(1) in world.listed()


def test_a_saved_clip_whose_info_file_was_lost_still_opens_by_its_clip_id(world):
    """게임 기록의 savedClipId 가 가리키는 클립이 정보(json)만 사라지고 영상은 남은 경우(plan 2-8) 재생 요청이 404 로 막히지 않는다."""
    clip_id = "20261002_114327_01"
    folder = world.resolved.clips_root / "자동 보관"
    folder.mkdir(parents=True)
    (folder / f"{clip_id}.mp4").write_bytes(b"clip" * 100)

    assert world.client.get(f"/api/clips/{clip_id}").status_code == 200
    assert world.client.get(f"/api/clips/{clip_id}/video").status_code == 200
    assert world.client.get(f"/api/clips/{clip_id}/proxy").status_code == 200
    assert world.client.get("/api/clips/20261002_000000_01").status_code == 404


def bulk_delete(w: World, clip_ids: set[str]):
    items = [i["relPath"] for i in w.client.post("/api/clip-cleanup/preview", json={}).json()["items"] if i["id"] in clip_ids]
    return w.client.post("/api/clip-cleanup/delete", json={"items": items})


@pytest.mark.parametrize("state", STATES)
def test_bulk_cleanup_removes_chosen_clips_and_they_never_come_back(world, state):
    """클립 탭 일괄 정리: 고른 클립만 지워지고 게임 행은 남으며, 앱을 다시 켜도(영상 게임 이전 코드 포함) 클립이 돌아오지 않는다."""
    world.seed(**STATES[state])
    counts = lambda: {c["name"]: c["clipCount"] for c in world.client.get("/api/categories").json()["categories"]}
    before = counts()
    chosen = {i["id"] for i in world.client.post("/api/clip-cleanup/preview", json={}).json()["items"]}

    response = bulk_delete(world, chosen)

    assert response.status_code == 200 and response.json()["deleted"] == before["자동 보관"] + before["보관함"]
    assert counts()["자동 보관"] == 0 and counts()["보관함"] == 0
    assert world.listed() == {world.key(1), world.key(2)}
    world.restart()
    assert migrate_legacy_vod_games(world.resolved.library_vod, world.resolved.games_vod) == []
    assert counts()["자동 보관"] == 0 and counts()["보관함"] == 0
    assert world.listed() == {world.key(1), world.key(2)}
    assert world.client.get("/api/clip-cleanup/orphans").json()["orphans"] == []


CLIP_TAB_DELETES = {
    "클립 탭 삭제": lambda w, clip_id, video: w.client.post("/api/library/delete", json={"items": [f"보관함/{video.name}"]}),
    "클립 탭 일괄 정리": lambda w, clip_id, video: bulk_delete(w, {clip_id}),
}


@pytest.mark.parametrize("path", CLIP_TAB_DELETES)
def test_clip_tab_delete_of_a_deleted_steam_games_last_clip_does_not_revive_the_game(world, path):
    """스팀 클립만 남은 옛 게임: 게임을 지우고 남긴 보관 클립을 클립 탭에서 지우면 게임 기록(.games)이 생겨도 앱을 다시 켤 때 게임이 되살아나지 않는다."""
    from lumia_briefing_room.pipeline.legacy_games import migrate_legacy_games

    lib = world.resolved.library_steam
    lib.mkdir(parents=True, exist_ok=True)
    clip_id = "20260930_002400_01"
    (lib / f"{clip_id}.json").write_text(json.dumps({
        "title": "t", "sessionDir": "bg_1", "matchStartUtc": "2026-09-30T00:24:00Z", "tags": [], "pinned": False,
        "matchResult": {"placement": 3, "outcome": "x"},
    }), encoding="utf-8")
    video = world.resolved.clips_root / "보관함" / f"{clip_id}.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"c" * 100)
    [key] = migrate_legacy_games(lib, world.resolved.games_steam)
    steam_keys = lambda: {g["key"] for g in world.client.get("/api/games", params={"source": "steam"}).json()["games"]}
    assert steam_keys() == {key}
    assert world.client.post(f"/api/games/{key}/delete", json={"target": "all"}).status_code == 200
    assert video.exists() and steam_keys() == set()

    assert CLIP_TAB_DELETES[path](world, clip_id, video).status_code == 200

    assert not video.exists()
    world.restart()
    assert steam_keys() == set()
    assert migrate_legacy_games(lib, world.resolved.games_steam) == []


def test_deleted_orphan_info_does_not_come_back(world):
    """탐색기에서 영상만 지운 클립의 남은 정보를 지우면 앱을 다시 켜도 목록·남은 정보 목록에 돌아오지 않고, 게임 행은 남는다."""
    world.seed()
    [auto] = [c for c in world.client.post("/api/clip-cleanup/preview", json={}).json()["items"]]
    (world.resolved.clips_root / auto["relPath"]).unlink()
    orphans = lambda: [o["key"] for o in world.client.get("/api/clip-cleanup/orphans").json()["orphans"]]
    assert orphans() == [f"vod:{auto['id']}"]

    assert world.client.post("/api/clip-cleanup/orphans/delete", json={"keys": orphans()}).json()["deleted"] == 1

    assert not (world.resolved.library_vod / f"{auto['id']}.json").exists()
    world.restart()
    assert orphans() == []
    assert world.listed() == {world.key(1), world.key(2)}
