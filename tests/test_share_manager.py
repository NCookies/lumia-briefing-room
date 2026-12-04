import json
from pathlib import Path

import httpx
import pytest

from lumia_briefing_room.config import Config, save_config
from lumia_briefing_room.share.client import ShareClient, ShareFailure
from lumia_briefing_room.share.manager import Encoded, LinkStore, ShareManager, share_switch_on

INSTALL = "6f1c2a3e-8b4d-4e2a-9c1f-0a1b2c3d4e5f"
ENV = {"LUMIA_RECEIVER_URL": "https://receiver.test", "LUMIA_RECEIVER_TOKEN": "tok", "LUMIA_SHARE_ENABLED": "1"}


class FakeReceiver:
    def __init__(self, *, enabled=True, max_bytes=200_000_000, fail_create=None):
        self.enabled = enabled
        self.max_bytes = max_bytes
        self.fail_create = fail_create
        self.requests: list[httpx.Request] = []
        self.created: list[dict] = []
        self.objects: dict[str, tuple[bytes, dict]] = {}
        self.active: dict[str, dict] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url, method = request.url, request.method
        if url.host == "objects.test":
            assert "x-api-token" not in request.headers
            self.objects[url.path] = (request.read(), dict(request.headers))
            return httpx.Response(200)
        assert request.headers["x-api-token"] == "tok"
        path = url.path
        if path == "/v1/share/config":
            if not self.enabled:
                return httpx.Response(200, json={"enabled": False})
            return httpx.Response(200, json={"enabled": True, "lifetimes": [30, 90], "maxBytes": self.max_bytes,
                                             "maxDurationSec": 180, "videoKbps": 5000, "maxHeight": 1080})
        if path == "/v1/shares" and method == "POST":
            if self.fail_create:
                return httpx.Response(self.fail_create[0], json={"detail": self.fail_create[1]})
            body = json.loads(request.content)
            self.created.append(body)
            sid = f"abcde{len(self.created):05d}"
            return httpx.Response(200, json={"shareId": sid, "uploadUrl": f"https://objects.test/{sid}.mp4",
                                             "thumbnailUploadUrl": f"https://objects.test/{sid}.jpg",
                                             "uploadExpiresAt": "2026-12-04T12:30:00Z"})
        if path.endswith("/complete"):
            sid = path.split("/")[3]
            info = {"shareId": sid, "pageUrl": f"https://lumia.test/c/{sid}", "lifetimeDays": 30,
                    "sizeBytes": len(self.objects[f"/{sid}.mp4"][0]), "durationSec": 12.0,
                    "createdAt": "2026-12-04T12:00:00Z", "expiresAt": "2099-01-03T12:00:00Z"}
            self.active[sid] = info
            return httpx.Response(200, json=info)
        if path == f"/v1/installs/{INSTALL}/shares":
            return httpx.Response(200, json={"shares": list(self.active.values())})
        if method == "DELETE" and path.startswith(f"/v1/installs/{INSTALL}/shares/"):
            sid = path.rsplit("/", 1)[1]
            return httpx.Response(200, json={"deleted": self.active.pop(sid, None) is not None})
        return httpx.Response(404, json={"detail": "not found"})


def fake_encoder(calls):
    def encode(source, work, *, kbps, max_height, duration_sec, on_progress=None):
        calls.append({"kbps": kbps, "max_height": max_height})
        video = work / "share.mp4"
        video.write_bytes(b"v" * 3000)
        thumb = work / "share.jpg"
        thumb.write_bytes(b"j" * 10)
        if on_progress:
            on_progress(1.0)
        return Encoded(video=video, thumbnail=thumb, width=1920, height=1080, duration_sec=12.0)

    return encode


@pytest.fixture
def setup(tmp_path):
    config_path = tmp_path / "config.json"
    cfg = Config()
    cfg.player.nickname = "비밀닉네임"
    save_config(cfg, config_path)
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"hevc")

    def make(receiver=None, environ=None, calls=None):
        receiver = receiver or FakeReceiver()
        manager = ShareManager(
            config_path=config_path,
            encoder=fake_encoder(calls if calls is not None else []),
            client_factory=lambda ep: ShareClient(ep, transport=httpx.MockTransport(receiver)),
            links_path=tmp_path / "share_links.json",
            work_dir=tmp_path / "work",
            environ=ENV if environ is None else environ,
            bundled={},
            frozen=False,
            install_id=lambda: INSTALL,
        )
        return manager, receiver

    return make, source, tmp_path


def run(manager, source, clip_id="20261204_120000_01", lifetime=30):
    job = {"jobId": "j1", "clipId": clip_id, "state": "running", "stage": "encode", "progress": 0.0, "message": "", "link": None}
    manager.jobs["j1"] = job
    manager.run_sync(job, clip_id=clip_id, clip_uid="uid-1", source=source, duration_sec=12.0, lifetime_days=lifetime)
    return job


def test_switch_comes_from_env_or_bundle():
    assert share_switch_on({}, {}) is False
    assert share_switch_on({}, {"share": True}) is True
    assert share_switch_on({"LUMIA_SHARE_ENABLED": "0"}, {"share": True}) is False
    assert share_switch_on({"LUMIA_SHARE_ENABLED": "1"}, {}) is True


def test_status_uses_no_network_when_switch_is_off(setup):
    make, _, _ = setup
    manager, receiver = make(environ={k: v for k, v in ENV.items() if k != "LUMIA_SHARE_ENABLED"})
    assert manager.status() == {"available": False, "reason": "off"}
    assert receiver.requests == []


def test_status_without_endpoint_is_off_without_network(setup):
    make, _, _ = setup
    manager, receiver = make(environ={"LUMIA_SHARE_ENABLED": "1"})
    assert manager.status()["reason"] == "no-endpoint"
    assert receiver.requests == []


def test_status_follows_server_flag_and_is_cached(setup):
    make, _, _ = setup
    manager, receiver = make()
    status = manager.status()
    assert status == {"available": True, "lifetimes": [30, 90], "maxDurationSec": 180, "maxBytes": 200_000_000}
    manager.status()
    assert len(receiver.requests) == 1
    off, _ = make(FakeReceiver(enabled=False))
    assert off.status() == {"available": False, "reason": "server-off"}


def test_status_when_server_unreachable(setup):
    make, _, _ = setup

    def down(request):
        raise httpx.ConnectError("down")

    manager, _ = make(receiver=down)
    assert manager.status() == {"available": False, "reason": "unreachable"}


def test_share_uploads_video_and_thumbnail_directly_and_saves_the_link(setup):
    make, source, tmp_path = setup
    calls = []
    manager, receiver = make(calls=calls)
    job = run(manager, source)
    assert job["state"] == "done", job["message"]
    assert job["link"]["pageUrl"] == "https://lumia.test/c/abcde00001"
    assert calls == [{"kbps": 5000, "max_height": 1080}]
    body, headers = receiver.objects["/abcde00001.mp4"]
    assert len(body) == 3000 and headers["content-type"] == "video/mp4" and headers["content-length"] == "3000"
    assert receiver.objects["/abcde00001.jpg"][1]["content-type"] == "image/jpeg"
    assert manager.link_for_clip("20261204_120000_01")["shareId"] == "abcde00001"
    assert not list((tmp_path / "work").iterdir())


def test_share_payload_has_only_size_duration_resolution_and_install(setup):
    make, source, _ = setup
    manager, receiver = make()
    run(manager, source)
    (payload,) = receiver.created
    assert set(payload) == {"installId", "schemaVersion", "mode", "lifetimeDays", "sizeBytes", "durationSec",
                            "width", "height", "thumbnailBytes"}
    assert payload["mode"] == "dev" and payload["sizeBytes"] == 3000 and payload["thumbnailBytes"] == 10
    sent = b"".join(r.content for r in receiver.requests if r.url.host != "objects.test")
    assert "비밀닉네임".encode() not in sent and b"clip.mp4" not in sent


def test_share_payload_matches_the_contract(setup):
    from jsonschema import Draft202012Validator

    contract = json.loads((Path(__file__).resolve().parents[1] / "contract" / "receiver.schema.json").read_text(encoding="utf-8"))
    make, source, _ = setup
    manager, receiver = make()
    run(manager, source)
    validator = Draft202012Validator({"$ref": "#/$defs/ShareCreate", "$defs": contract["$defs"]})
    assert not list(validator.iter_errors(receiver.created[0]))


def test_encoded_file_over_the_server_limit_is_not_uploaded(setup):
    make, source, _ = setup
    manager, receiver = make(FakeReceiver(max_bytes=1000))
    job = run(manager, source)
    assert job["state"] == "failed" and "한도" in job["message"]
    assert receiver.created == [] and receiver.objects == {}


def test_quota_message_from_server_is_shown(setup):
    make, source, _ = setup
    manager, _ = make(FakeReceiver(fail_create=(409, {"code": "daily", "message": "오늘 공유할 수 있는 횟수를 다 썼습니다"})))
    job = run(manager, source)
    assert job["state"] == "failed" and job["message"] == "오늘 공유할 수 있는 횟수를 다 썼습니다"


def test_start_refuses_long_clips_and_unknown_lifetimes(setup):
    make, source, _ = setup
    manager, _ = make()
    with pytest.raises(ShareFailure, match="180초"):
        manager.start(clip_id="c", clip_uid=None, source=source, duration_sec=200, lifetime_days=30)
    with pytest.raises(ShareFailure):
        manager.start(clip_id="c", clip_uid=None, source=source, duration_sec=20, lifetime_days=7)


def test_list_prefers_server_and_prunes_local_links_deleted_elsewhere(setup):
    make, source, tmp_path = setup
    manager, receiver = make()
    run(manager, source)
    LinkStore(tmp_path / "share_links.json").add({"shareId": "gone000000", "expiresAt": "2099-01-01T00:00:00Z"})
    listed = manager.list_links()
    assert listed["source"] == "server"
    assert [l["shareId"] for l in listed["links"]] == ["abcde00001"]
    assert listed["links"][0]["clipId"] == "20261204_120000_01"
    assert [l["shareId"] for l in manager.links.load()] == ["abcde00001"]


def test_list_falls_back_to_local_when_offline(setup):
    make, source, tmp_path = setup
    manager, _ = make()
    run(manager, source)

    def down(request):
        raise httpx.ConnectError("down")

    offline, _ = make(receiver=down)
    listed = offline.list_links()
    assert listed["source"] == "local" and [l["shareId"] for l in listed["links"]] == ["abcde00001"]


def test_delete_removes_on_server_and_locally(setup):
    make, source, _ = setup
    manager, receiver = make()
    run(manager, source)
    assert manager.delete("abcde00001") is True
    assert receiver.active == {} and manager.links.load() == []
    assert manager.link_for_clip("20261204_120000_01") is None


def _top_level_boxes(path: Path) -> list[bytes]:
    data = path.read_bytes()
    boxes, pos = [], 0
    while pos + 8 <= len(data):
        size = int.from_bytes(data[pos:pos + 4], "big")
        boxes.append(data[pos + 4:pos + 8])
        if size < 8:
            break
        pos += size
    return boxes


def test_real_encode_makes_1080p_h264_aac_faststart_and_a_thumbnail(tmp_path):
    import subprocess

    from conftest import FFMPEG_PATH
    from lumia_briefing_room.share.manager import encode_for_share
    from lumia_briefing_room.video.vod import find_ffprobe

    if FFMPEG_PATH is None:
        pytest.skip("ffmpeg를 찾을 수 없다")
    src = tmp_path / "clip.mp4"
    subprocess.run(
        [str(FFMPEG_PATH), "-hide_banner", "-v", "error", "-y",
         "-f", "lavfi", "-i", "testsrc=size=2560x1440:rate=30:duration=3",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
         "-c:v", "mpeg4", "-q:v", "5", "-c:a", "aac", "-shortest", str(src)],
        check=True, capture_output=True,
    )
    work = tmp_path / "work"
    work.mkdir()
    progress = []
    encoded = encode_for_share(src, work, kbps=4000, max_height=1080, duration_sec=3, on_progress=progress.append)
    probe = subprocess.run(
        [str(find_ffprobe(FFMPEG_PATH)), "-v", "error", "-show_entries", "stream=codec_name,codec_type,height",
         "-of", "json", str(encoded.video)],
        capture_output=True, text=True, check=True,
    ).stdout
    streams = {s["codec_type"]: s for s in json.loads(probe)["streams"]}
    assert streams["video"]["codec_name"] == "h264" and streams["video"]["height"] == 1080
    assert streams["audio"]["codec_name"] == "aac"
    assert (encoded.width, encoded.height) == (1920, 1080)
    boxes = _top_level_boxes(encoded.video)
    assert boxes.index(b"moov") < boxes.index(b"mdat")
    assert encoded.thumbnail is not None and encoded.thumbnail.stat().st_size > 0
    assert progress and progress[-1] == 1.0
