"""클립 공유용 수신 서버·오브젝트 스토리지 클라이언트. 실패는 `ShareFailure`(사용자에게 보일 문구)로만 내보낸다.

업로드 주소(PAR)는 오브젝트 스토리지 주소라 수신 서버 토큰을 붙이지 않는 별도 클라이언트로 PUT 한다.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx

from lumia_briefing_room.telemetry.client import Endpoint

log = logging.getLogger("lumia_briefing_room.share")

TIMEOUT_SEC = 15.0
UPLOAD_TIMEOUT = httpx.Timeout(60.0, connect=15.0)
CHUNK = 1024 * 1024
NETWORK_MESSAGE = "서버에 연결하지 못했습니다. 인터넷 연결을 확인하고 잠시 뒤 다시 시도해 주세요"


class ShareFailure(Exception):
    def __init__(self, message: str, *, status: int | None = None, code: str | None = None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def _detail(response: httpx.Response) -> tuple[str | None, str | None]:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        return None, None
    if isinstance(detail, dict):
        return detail.get("message"), detail.get("code")
    return None, None


class ShareClient:
    def __init__(self, endpoint: Endpoint, *, transport: httpx.BaseTransport | None = None):
        self._api = httpx.Client(
            base_url=endpoint.url.rstrip("/"),
            headers={"X-Api-Token": endpoint.token, "User-Agent": "lumia-briefing-room"},
            timeout=TIMEOUT_SEC,
            transport=transport,
        )
        self._objects = httpx.Client(timeout=UPLOAD_TIMEOUT, transport=transport, headers={"User-Agent": "lumia-briefing-room"})

    def close(self) -> None:
        self._api.close()
        self._objects.close()

    def _call(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = self._api.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            log.info("공유 서버 요청 실패 (%s %s): %s", method, path, type(exc).__name__)
            raise ShareFailure(NETWORK_MESSAGE) from exc
        if response.status_code >= 400:
            message, code = _detail(response)
            if response.status_code == 429:
                message = "요청이 너무 많아 서버가 잠시 막았습니다. 한 시간쯤 뒤 다시 시도해 주세요"
            raise ShareFailure(
                message or f"서버가 요청을 처리하지 못했습니다 (HTTP {response.status_code})",
                status=response.status_code, code=code,
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise ShareFailure("서버 응답을 읽지 못했습니다") from exc
        if not isinstance(data, dict):
            raise ShareFailure("서버 응답을 읽지 못했습니다")
        return data

    def config(self) -> dict:
        return self._call("GET", "/v1/share/config")

    def create(self, payload: dict) -> dict:
        return self._call("POST", "/v1/shares", json=payload)

    def complete(self, share_id: str, install_id: str) -> dict:
        return self._call("POST", f"/v1/shares/{share_id}/complete", json={"installId": install_id})

    def list(self, install_id: str) -> list[dict]:
        shares = self._call("GET", f"/v1/installs/{install_id}/shares").get("shares")
        return shares if isinstance(shares, list) else []

    def delete(self, install_id: str, share_id: str) -> bool:
        return bool(self._call("DELETE", f"/v1/installs/{install_id}/shares/{share_id}").get("deleted"))

    def upload(self, url: str, path: Path, content_type: str, on_progress: Callable[[int], None] | None = None) -> None:
        size = path.stat().st_size

        def chunks() -> Iterator[bytes]:
            sent = 0
            with path.open("rb") as f:
                while block := f.read(CHUNK):
                    sent += len(block)
                    yield block
                    if on_progress:
                        on_progress(sent)

        try:
            response = self._objects.put(
                url, content=chunks(), headers={"Content-Type": content_type, "Content-Length": str(size)}
            )
        except httpx.HTTPError as exc:
            log.info("공유 영상 업로드 실패: %s", type(exc).__name__)
            raise ShareFailure("영상을 올리지 못했습니다. 인터넷 연결을 확인하고 다시 시도해 주세요") from exc
        if response.status_code >= 300:
            log.info("공유 영상 업로드 거절: HTTP %s", response.status_code)
            raise ShareFailure(f"영상을 올리지 못했습니다 (HTTP {response.status_code})", status=response.status_code)
