"""E2E 용 가짜 공유 수신 서버. 네트워크 없이 `ShareManager` 를 가짜 인코더·가짜 수신기(httpx.MockTransport)로 만든다.

받은 요청(메서드·주소·JSON 본문)은 로그 파일에 JSON 목록으로 남겨 시나리오가 "무엇이 서버로 갔는지" 를 확인한다.
"""

import json
import threading
import time
from pathlib import Path

import httpx

from lumia_briefing_room.share.client import ShareClient
from lumia_briefing_room.share.manager import Encoded, ShareManager

INSTALL = "6f1c2a3e-8b4d-4e2a-9c1f-0a1b2c3d4e5f"
ENV = {"LUMIA_RECEIVER_URL": "https://receiver.test", "LUMIA_RECEIVER_TOKEN": "tok", "LUMIA_SHARE_ENABLED": "1"}


class FakeReceiver:
    def __init__(self, log_path: Path, *, enabled: bool = True):
        self.log_path = log_path
        self.enabled = enabled
        self.log: list[dict] = []
        self.created: dict[str, dict] = {}
        self.objects: dict[str, int] = {}
        self.active: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._flush()

    def _flush(self) -> None:
        self.log_path.write_text(json.dumps(self.log, ensure_ascii=False), encoding="utf-8")

    def _record(self, request: httpx.Request) -> None:
        entry: dict = {"method": request.method, "url": str(request.url)}
        if "json" in request.headers.get("content-type", ""):
            entry["body"] = json.loads(request.content)
        with self._lock:
            self.log.append(entry)
            self._flush()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self._record(request)
        url, method, path = request.url, request.method, request.url.path
        if url.host == "objects.test":
            self.objects[path] = len(request.read())
            return httpx.Response(200)
        if path == "/v1/share/config":
            if not self.enabled:
                return httpx.Response(200, json={"enabled": False})
            return httpx.Response(200, json={"enabled": True, "lifetimes": [30, 90], "maxBytes": 200_000_000,
                                             "maxDurationSec": 180, "videoKbps": 5000, "maxHeight": 1080})
        if path == "/v1/shares" and method == "POST":
            body = json.loads(request.content)
            sid = f"abcde{len(self.created) + 1:05d}"
            self.created[sid] = body
            return httpx.Response(200, json={"shareId": sid, "uploadUrl": f"https://objects.test/{sid}.mp4",
                                             "thumbnailUploadUrl": f"https://objects.test/{sid}.jpg",
                                             "uploadExpiresAt": "2099-01-01T00:30:00Z"})
        if path.endswith("/complete"):
            sid = path.split("/")[3]
            days = self.created[sid]["lifetimeDays"]
            info = {"shareId": sid, "pageUrl": f"https://lumia.test/c/{sid}", "lifetimeDays": days,
                    "sizeBytes": self.objects.get(f"/{sid}.mp4", 0), "durationSec": 12.0,
                    "createdAt": "2026-12-04T12:00:00Z", "expiresAt": "2099-01-03T12:00:00Z"}
            self.active[sid] = info
            return httpx.Response(200, json=info)
        if path == f"/v1/installs/{INSTALL}/shares":
            return httpx.Response(200, json={"shares": list(self.active.values())})
        if method == "DELETE" and path.startswith(f"/v1/installs/{INSTALL}/shares/"):
            return httpx.Response(200, json={"deleted": self.active.pop(path.rsplit("/", 1)[1], None) is not None})
        return httpx.Response(404, json={"detail": "not found"})


def fake_encoder(source, work, *, kbps, max_height, duration_sec, on_progress=None):
    video = work / "share.mp4"
    video.write_bytes(b"v" * 3000)
    thumb = work / "share.jpg"
    thumb.write_bytes(b"j" * 10)
    if on_progress:
        on_progress(0.45)
        time.sleep(1.2)
        on_progress(1.0)
    return Encoded(video=video, thumbnail=thumb, width=1920, height=1080, duration_sec=12.0)


def make_manager(config_path: Path, home: Path, log_path: Path, *, enabled: bool = True) -> ShareManager:
    receiver = FakeReceiver(log_path, enabled=enabled)
    return ShareManager(
        config_path=config_path,
        encoder=fake_encoder,
        client_factory=lambda endpoint: ShareClient(endpoint, transport=httpx.MockTransport(receiver)),
        links_path=home / "share_links.json",
        work_dir=home / "share_work",
        environ=ENV,
        bundled={},
        frozen=False,
        install_id=lambda: INSTALL,
    )
