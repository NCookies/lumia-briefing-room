import json
import time
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from lumia_briefing_room.api.app import create_app
from lumia_briefing_room.config import Config, PathsConfig, resolve_paths
from lumia_briefing_room.share.client import ShareClient
from lumia_briefing_room.share.manager import ShareManager

from test_share_manager import ENV, INSTALL, FakeReceiver, fake_encoder


def _write_clip(clips_dir: Path, clip_id: str, **meta) -> None:
    clips_dir.mkdir(parents=True, exist_ok=True)
    (clips_dir / f"{clip_id}.mp4").write_bytes(b"video")
    body = {"title": "제목은 안 나간다", "memo": "메모도", "durationSec": 12.0, "clipUid": "u-1", **meta}
    (clips_dir / f"{clip_id}.json").write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")


@pytest.fixture
def env(tmp_path):
    cfg = Config(paths=PathsConfig(clips=tmp_path / "clips", temp=tmp_path / "tmp"))
    app = create_app(cfg, config_path=tmp_path / "c.json")
    receiver = FakeReceiver()
    app.state.share_manager = ShareManager(
        config_path=tmp_path / "c.json", encoder=fake_encoder([]),
        client_factory=lambda ep: ShareClient(ep, transport=httpx.MockTransport(receiver)),
        links_path=tmp_path / "links.json", work_dir=tmp_path / "work", environ=ENV, bundled={}, frozen=False,
        install_id=lambda: INSTALL,
    )
    resolved = resolve_paths(cfg.paths)
    return TestClient(app), receiver, resolved


def _wait(client, job_id):
    deadline = time.time() + 10
    while time.time() < deadline:
        job = client.get(f"/api/share/jobs/{job_id}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.02)
    raise AssertionError("공유 작업이 끝나지 않았다")


def test_status_reports_server_capability(env):
    client, _, _ = env
    assert client.get("/api/share/status").json()["available"] is True


def test_status_is_off_without_switch_and_without_network(tmp_path):
    cfg = Config(paths=PathsConfig(clips=tmp_path / "clips", temp=tmp_path / "tmp"))
    app = create_app(cfg, config_path=tmp_path / "c.json")
    receiver = FakeReceiver()
    app.state.share_manager = ShareManager(
        config_path=tmp_path / "c.json", client_factory=lambda ep: ShareClient(ep, transport=httpx.MockTransport(receiver)),
        environ={}, bundled={}, links_path=tmp_path / "l.json",
    )
    assert TestClient(app).get("/api/share/status").json() == {"available": False, "reason": "off"}
    assert receiver.requests == []


def test_steam_clip_is_shared_and_link_is_remembered(env):
    client, receiver, resolved = env
    _write_clip(resolved.library_steam, "20261204_120000_01")
    info = client.get("/api/share/clips/20261204_120000_01").json()
    assert info == {"eligible": True, "reason": None, "durationSec": 12.0, "link": None}
    job_id = client.post("/api/share/clips/20261204_120000_01", json={"lifetimeDays": 90}).json()["jobId"]
    job = _wait(client, job_id)
    assert job["state"] == "done" and job["link"]["pageUrl"].startswith("https://lumia.test/c/")
    assert receiver.created[0]["lifetimeDays"] == 90
    sent = b"".join(r.content for r in receiver.requests if r.url.host != "objects.test").decode()
    assert "제목" not in sent and "메모" not in sent
    assert client.get("/api/share/clips/20261204_120000_01").json()["link"]["shareId"] == job["link"]["shareId"]
    links = client.get("/api/share/links").json()
    assert links["source"] == "server" and links["links"][0]["clipId"] == "20261204_120000_01"
    assert client.delete(f"/api/share/links/{job['link']['shareId']}").json() == {"deleted": True}
    assert client.get("/api/share/clips/20261204_120000_01").json()["link"] is None


def test_vod_and_unknown_clips_are_not_shareable(env):
    client, receiver, resolved = env
    _write_clip(resolved.library_vod, "vod_abc_01")
    info = client.get("/api/share/clips/vod_abc_01").json()
    assert info["eligible"] is False and "스팀 녹화" in info["reason"]
    r = client.post("/api/share/clips/vod_abc_01", json={"lifetimeDays": 30})
    assert r.status_code == 400
    assert client.post("/api/share/clips/nope", json={"lifetimeDays": 30}).status_code == 404
    assert receiver.created == []


def test_bad_lifetime_and_too_long_clip_are_refused(env):
    client, _, resolved = env
    _write_clip(resolved.library_steam, "a", durationSec=400.0)
    _write_clip(resolved.library_steam, "b")
    assert client.post("/api/share/clips/a", json={"lifetimeDays": 30}).status_code == 400
    assert client.post("/api/share/clips/b", json={"lifetimeDays": "30"}).status_code == 400
    assert client.post("/api/share/clips/b", json={"lifetimeDays": 7}).status_code == 400
