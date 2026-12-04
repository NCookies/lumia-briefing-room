"""클립 일괄 정리 API: 카테고리·기간·게임으로 골라 미리 보고 지우기, 영상 없는 클립 정보 찾기 (spec/ui.md "클립 일괄 정리")."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lumia_briefing_room.api.app import create_app
from lumia_briefing_room.config import Config, PathsConfig, resolve_paths
from lumia_briefing_room.pipeline import clip_cleanup, delete_helper
from lumia_briefing_room.pipeline.proxy import proxy_file

KEY = "20260930_002400"
PINNED_KEY = "20260920_100000"


class Env:
    def __init__(self, tmp_path: Path, *, legacy: bool = False):
        if legacy:
            paths = PathsConfig(clips=tmp_path / "clips", vod_clips=tmp_path / "vod", temp=tmp_path / "tmp")
        else:
            paths = PathsConfig(root=tmp_path / "store", temp=tmp_path / "tmp")
        self.cfg = Config(paths=paths)
        self.cfg.ui.delete_mode = "permanent"
        self.resolved = resolve_paths(self.cfg.paths)
        self.client = TestClient(create_app(self.cfg, config_path=tmp_path / "config.json"))

    @property
    def lib(self) -> Path:
        return self.resolved.library_steam

    def add_clip(self, clip_id: str, category: str, *, start: str = "2026-09-30T00:24:00Z", size: int = 100, label: str | None = None) -> Path:
        self.lib.mkdir(parents=True, exist_ok=True)
        meta = {
            "title": f"제목 {clip_id}", "sessionDir": "bg_1", "matchStartUtc": start, "tags": ["kill"], "pinned": False,
            "thumbnailPath": f".thumbs/{clip_id}.jpg", "matchResult": {"placement": 2, "outcome": "x"},
        }
        if label:
            meta["userLabel"] = label
        (self.lib / f"{clip_id}.json").write_text(json.dumps(meta), encoding="utf-8")
        (self.lib / ".thumbs").mkdir(exist_ok=True)
        (self.lib / ".thumbs" / f"{clip_id}.jpg").write_bytes(b"t")
        proxy = proxy_file(self.resolved.proxy_cache, clip_id)
        proxy.parent.mkdir(parents=True, exist_ok=True)
        proxy.write_bytes(b"p")
        video = self.resolved.clips_root / category / f"{clip_id}.mp4"
        video.parent.mkdir(parents=True, exist_ok=True)
        video.write_bytes(b"v" * size)
        return video

    def add_game(self, key: str, clip_ids: list[str], *, pinned: bool = False, start: str = "2026-09-30T00:24:00Z") -> Path:
        folder = self.resolved.games_steam / key
        folder.mkdir(parents=True)
        cands = [{"id": f"{key}_{i:02d}", "start": 10.0 * i, "end": 10.0 * i + 5, "tags": ["kill"], "certain": True,
                  "user": {"savedClipId": cid, "savedStart": 1.0, "savedEnd": 2.0}} for i, cid in enumerate(clip_ids, 1)]
        (folder / "game.json").write_text(json.dumps({
            "gameKey": key, "matchStartUtc": start, "sessionDir": "bg_1", "gameMode": "battle_royale",
            "matchResult": {"placement": 1}, "portraits": {}, "pinned": pinned, "fullVideo": None,
            "candidates": cands, "userCandidates": [], "markers": [],
        }), encoding="utf-8")
        return folder

    def preview(self, **criteria) -> dict:
        response = self.client.post("/api/clip-cleanup/preview", json=criteria)
        assert response.status_code == 200, response.text
        return response.json()

    def delete(self, items: list[str]) -> dict:
        response = self.client.post("/api/clip-cleanup/delete", json={"items": items})
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(clip_cleanup, "_now", lambda: datetime(2026, 12, 4, tzinfo=timezone.utc))
    return Env(tmp_path)


def rels(body: dict) -> list[str]:
    return sorted(i["relPath"] for i in body["items"])


def test_preview_covers_every_category_and_splits_user_archived_from_auto(env):
    env.add_clip("a1", "자동 보관", size=100)
    env.add_clip("a2", "자동 보관", size=200)
    env.add_clip("k1", "보관함", size=300)
    env.add_clip("u1", "아야", size=400)

    body = env.preview()

    assert body["enabled"] is True
    assert rels(body) == ["보관함/k1.mp4", "아야/u1.mp4", "자동 보관/a1.mp4", "자동 보관/a2.mp4"]
    assert (body["count"], body["totalBytes"]) == (4, 1000)
    assert body["auto"] == {"count": 2, "bytes": 300}
    assert body["user"] == {"count": 2, "bytes": 700}
    assert {c["name"]: c["count"] for c in body["categories"]} == {"보관함": 1, "아야": 1, "자동 보관": 2}
    item = next(i for i in body["items"] if i["relPath"] == "아야/u1.mp4")
    assert item["userArchived"] is True and item["category"] == "아야" and item["title"] == "제목 u1"


def test_preview_filters_by_category_period_and_game(env):
    env.add_clip("old", "자동 보관", start="2026-01-01T03:00:00Z")
    env.add_clip("new", "자동 보관", start="2026-11-20T03:00:00Z")
    env.add_clip("kept", "보관함", start="2026-01-01T03:00:00Z")
    env.add_game(KEY, ["new"])

    assert rels(env.preview(categories=["자동 보관"])) == ["자동 보관/new.mp4", "자동 보관/old.mp4"]
    assert rels(env.preview(olderThanDays=30)) == ["보관함/kept.mp4", "자동 보관/old.mp4"]
    assert rels(env.preview(dateFrom="2026-11-01", dateTo="2026-11-30")) == ["자동 보관/new.mp4"]
    assert rels(env.preview(gameKeys=[KEY])) == ["자동 보관/new.mp4"]
    games = env.preview()["games"]
    assert [(g["key"], g["count"]) for g in games] == [(KEY, 1)]


def test_clip_time_comes_from_the_game_when_the_clip_info_has_none(env):
    env.add_clip("c1", "자동 보관", start="")
    env.add_game(KEY, ["c1"], start="2026-01-01T00:00:00Z")

    assert rels(env.preview(olderThanDays=30)) == ["자동 보관/c1.mp4"]


def test_clips_of_pinned_games_are_left_out_and_counted(env):
    env.add_clip("p1", "자동 보관", size=50)
    env.add_clip("a1", "자동 보관", size=70)
    env.add_game(PINNED_KEY, ["p1"], pinned=True)

    body = env.preview()

    assert rels(body) == ["자동 보관/a1.mp4"]
    assert body["protected"] == {"count": 1, "bytes": 50}


def test_pinned_protection_follows_the_auto_cleanup_setting(env):
    env.add_clip("p1", "자동 보관")
    env.add_game(PINNED_KEY, ["p1"], pinned=True)
    env.client.put("/api/config", json={"retention": {"protectPinned": False}})

    assert rels(env.preview()) == ["자동 보관/p1.mp4"]


def test_delete_goes_through_the_clip_delete_path_and_only_touches_listed_items(env):
    a1 = env.add_clip("a1", "자동 보관", label="pvp")
    k1 = env.add_clip("k1", "보관함")
    folder = env.add_game(KEY, ["a1", "k1"])

    body = env.delete(["자동 보관/a1.mp4"])

    assert body == {"deleted": 1, "freedBytes": 100, "skippedProtected": 0, "missing": 0}
    assert not a1.exists() and not (env.lib / "a1.json").exists()
    assert not (env.lib / ".thumbs" / "a1.jpg").exists()
    assert not proxy_file(env.resolved.proxy_cache, "a1").exists()
    assert (env.lib / ".labels" / "a1.json").exists()
    assert list((env.lib / ".games").glob("*.json"))
    assert k1.exists() and (env.lib / "k1.json").exists()
    users = {c["id"]: c["user"] for c in json.loads((folder / "game.json").read_text(encoding="utf-8"))["candidates"]}
    assert "savedClipId" not in users[f"{KEY}_01"]
    assert users[f"{KEY}_02"]["savedClipId"] == "k1"


def test_delete_refuses_pinned_clips_even_when_listed(env):
    video = env.add_clip("p1", "자동 보관")
    env.add_game(PINNED_KEY, ["p1"], pinned=True)

    assert env.delete(["자동 보관/p1.mp4"])["skippedProtected"] == 1
    assert video.exists() and (env.lib / "p1.json").exists()


def test_a_video_that_vanished_after_the_preview_leaves_its_info_alone(env):
    """영상을 못 찾으면 정보(json)만 지우는 일이 없게 한다(plan §2-8)."""
    video = env.add_clip("a1", "자동 보관")
    video.unlink()

    assert env.delete(["자동 보관/a1.mp4", "../../escape.mp4"]) == {"deleted": 0, "freedBytes": 0, "skippedProtected": 0, "missing": 2}
    assert (env.lib / "a1.json").exists()


def test_copies_lose_only_the_video_and_keep_the_shared_info(env, monkeypatch):
    from lumia_briefing_room.pipeline import clip_files

    first = env.add_clip("a1", "자동 보관")
    second = env.resolved.clips_root / "보관함" / "copy.mp4"
    second.parent.mkdir(parents=True)
    second.write_bytes(first.read_bytes())
    monkeypatch.setattr(clip_files, "read_clip_uid", lambda path: "uid-1")
    meta = json.loads((env.lib / "a1.json").read_text(encoding="utf-8"))
    (env.lib / "a1.json").write_text(json.dumps({**meta, "clipUid": "uid-1"}), encoding="utf-8")

    listed = rels(env.preview())
    primary = next(r for r in listed if r.startswith("보관함"))
    assert env.delete([primary])["deleted"] == 1

    assert (env.lib / "a1.json").exists()


def test_recycle_mode_sends_files_to_the_recycle_bin(env, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(delete_helper, "_send2trash", sent.append)
    env.client.put("/api/config", json={"ui": {"deleteMode": "recycle"}})
    video = env.add_clip("a1", "자동 보관")

    env.delete(["자동 보관/a1.mp4"])

    assert str(video) in sent and str(env.lib / "a1.json") in sent


def test_the_mode_chosen_in_the_confirm_dialog_wins_over_the_saved_setting(env, monkeypatch):
    sent: list[str] = []
    monkeypatch.setattr(delete_helper, "_send2trash", sent.append)
    video = env.add_clip("a1", "자동 보관")
    env.add_clip("gone", "보관함").unlink()

    env.client.post("/api/clip-cleanup/delete", json={"items": ["자동 보관/a1.mp4"], "mode": "recycle"})
    env.client.post("/api/clip-cleanup/orphans/delete", json={"keys": ["steam:gone"], "mode": "recycle"})

    assert str(video) in sent and str(env.lib / "gone.json") in sent
    assert env.client.post("/api/clip-cleanup/delete", json={"items": ["x"], "mode": "shred"}).status_code == 400


def test_legacy_layout_has_no_bulk_cleanup(tmp_path):
    legacy = Env(tmp_path, legacy=True)
    assert legacy.preview() == {"enabled": False}
    assert legacy.client.get("/api/clip-cleanup/orphans").json() == {"enabled": False, "reachable": False, "orphans": []}


def test_bad_criteria_are_rejected(env):
    assert env.client.post("/api/clip-cleanup/preview", json={"olderThanDays": -1}).status_code == 400
    assert env.client.post("/api/clip-cleanup/preview", json={"dateFrom": "어제"}).status_code == 400
    assert env.client.post("/api/clip-cleanup/delete", json={"items": []}).status_code == 400


def orphan_keys(env) -> list[str]:
    body = env.client.get("/api/clip-cleanup/orphans").json()
    assert body["enabled"] is True
    return sorted(o["key"] for o in body["orphans"])


def test_info_left_by_a_video_deleted_in_explorer_is_listed_but_not_deleted(env):
    env.add_clip("alive", "자동 보관")
    env.add_clip("gone", "보관함").unlink()

    body = env.client.get("/api/clip-cleanup/orphans").json()

    assert body["reachable"] is True
    assert [o["key"] for o in body["orphans"]] == ["steam:gone"]
    orphan = body["orphans"][0]
    assert orphan["title"] == "제목 gone" and orphan["files"] == 3 and orphan["bytes"] > 0
    assert (env.lib / "gone.json").exists()


def test_nothing_is_an_orphan_while_the_clips_folder_is_unreachable(env):
    import shutil

    env.add_clip("a1", "자동 보관")
    shutil.rmtree(env.resolved.clips_root)

    body = env.client.get("/api/clip-cleanup/orphans").json()

    assert body == {"enabled": True, "reachable": False, "orphans": []}
    response = env.client.post("/api/clip-cleanup/orphans/delete", json={"keys": ["steam:a1"]})
    assert response.status_code == 409
    assert (env.lib / "a1.json").exists()


def test_deleting_chosen_orphans_removes_info_thumbnail_and_proxy(env):
    env.add_clip("gone", "보관함", label="pvp").unlink()
    env.add_clip("gone2", "보관함").unlink()
    folder = env.add_game(KEY, ["gone"])

    response = env.client.post("/api/clip-cleanup/orphans/delete", json={"keys": ["steam:gone"]})

    assert response.json() == {"deleted": 1, "skipped": 0}
    assert not (env.lib / "gone.json").exists() and not (env.lib / ".thumbs" / "gone.jpg").exists()
    assert not proxy_file(env.resolved.proxy_cache, "gone").exists()
    assert (env.lib / ".labels" / "gone.json").exists()
    assert (env.lib / "gone2.json").exists()
    cand = json.loads((folder / "game.json").read_text(encoding="utf-8"))["candidates"][0]
    assert "savedClipId" not in cand["user"]
    assert orphan_keys(env) == ["steam:gone2"]


def test_an_orphan_whose_video_came_back_is_not_deleted(env):
    video = env.add_clip("a1", "자동 보관")
    data = video.read_bytes()
    video.unlink()
    assert orphan_keys(env) == ["steam:a1"]
    video.write_bytes(data)

    response = env.client.post("/api/clip-cleanup/orphans/delete", json={"keys": ["steam:a1", "steam:nope"]})

    assert response.json() == {"deleted": 0, "skipped": 2}
    assert (env.lib / "a1.json").exists()
