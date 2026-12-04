"""클립 공유: 할당·쿼터·수명과 `/c/<id>` 공유 페이지. 영상은 앱이 쓰기 PAR 로 오브젝트 스토리지에 직접 올리고,
보는 사람은 읽기 PAR 로 직접 받는다. 기록(`data/shares/<shareId>.json`)에는 설치 ID·크기·길이·시각·객체 이름·PAR ID 만 둔다.
"""

from __future__ import annotations

import html
import json
import logging
import re
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from .config import Settings
from .objectstore import ObjectStore

log = logging.getLogger("receiver.shares")

ID_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ID_PATTERN = re.compile(r"^[a-zA-Z0-9]{10}$")
LIFETIMES = (30, 90)
RECORD_KEEP_DAYS = 30
LIVE = ("pending", "active")


class ShareError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


class ShareService:
    def __init__(self, root: Path, settings: Settings, store: ObjectStore, clock: Callable[[], datetime] | None = None):
        self.dir = root / "shares"
        self.settings = settings
        self.store = store
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = threading.Lock()

    # ── 기록 ─────────────────────────────────────────────────────────

    def _path(self, share_id: str) -> Path:
        return self.dir / f"{share_id}.json"

    def _load(self, share_id: str) -> dict | None:
        if not ID_PATTERN.match(share_id):
            return None
        try:
            return json.loads(self._path(share_id).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def _save(self, record: dict) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self._path(record["shareId"]).with_suffix(".tmp")
        tmp.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._path(record["shareId"]))

    def _all(self) -> list[dict]:
        if not self.dir.is_dir():
            return []
        records = []
        for path in self.dir.glob("*.json"):
            try:
                records.append(json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return records

    def _new_id(self) -> str:
        while True:
            share_id = "".join(secrets.choice(ID_ALPHABET) for _ in range(10))
            if not self._path(share_id).exists():
                return share_id

    def _is_live(self, record: dict, now: datetime) -> bool:
        return record["state"] in LIVE and _parse(record["expiresAt"]) > now

    # ── 공개 정보 ─────────────────────────────────────────────────────

    def config(self) -> dict:
        s = self.settings
        return {
            "enabled": True, "lifetimes": list(LIFETIMES), "maxBytes": s.share_max_bytes,
            "maxDurationSec": s.share_max_duration_sec, "videoKbps": s.share_video_kbps, "maxHeight": s.share_max_height,
        }

    def page_url(self, share_id: str) -> str:
        return f"{self.settings.share_public_url}/c/{share_id}"

    def info(self, record: dict) -> dict:
        return {
            "shareId": record["shareId"], "pageUrl": self.page_url(record["shareId"]),
            "lifetimeDays": record["lifetimeDays"], "sizeBytes": record["sizeBytes"],
            "durationSec": record["durationSec"], "createdAt": record["createdAt"], "expiresAt": record["expiresAt"],
        }

    # ── 앱 요청 ─────────────────────────────────────────────────────

    def create(self, *, install_id: str, mode: str, lifetime_days: int, size_bytes: int, duration_sec: float,
               width: int, height: int, thumbnail_bytes: int) -> dict:
        s = self.settings
        if lifetime_days not in LIFETIMES:
            raise ShareError(422, "lifetime", "보관 기간은 30일 또는 90일입니다")
        if size_bytes > s.share_max_bytes or duration_sec > s.share_max_duration_sec or thumbnail_bytes > s.share_thumb_max_bytes:
            raise ShareError(413, "too-large", "공유할 수 있는 길이·크기를 넘었습니다")
        with self._lock:
            now = self.clock()
            records = self._all()
            live = [r for r in records if self._is_live(r, now)]
            mine = [r for r in live if r["installId"] == install_id]
            if len(mine) >= s.share_install_max_active:
                raise ShareError(409, "active-count", "공유한 링크가 너무 많습니다. 안 쓰는 링크를 지워 주세요")
            if sum(r["sizeBytes"] for r in mine) + size_bytes > s.share_install_max_bytes:
                raise ShareError(409, "active-bytes", "공유한 영상의 합계 용량이 한도를 넘습니다. 안 쓰는 링크를 지워 주세요")
            day_ago = now - timedelta(days=1)
            if sum(1 for r in records if r["installId"] == install_id and _parse(r["createdAt"]) > day_ago) >= s.share_install_daily:
                raise ShareError(409, "daily", "오늘 공유할 수 있는 횟수를 다 썼습니다. 내일 다시 시도해 주세요")
            if sum(r["sizeBytes"] for r in live) + size_bytes > s.share_total_max_bytes:
                raise ShareError(409, "server-full", "공유 서버 저장 공간이 가득 찼습니다. 나중에 다시 시도해 주세요")
            share_id = self._new_id()
            prefix = f"d{lifetime_days}/{share_id}"
            upload_expires = now + timedelta(seconds=s.share_upload_ttl_sec)
            video_par, video_url = self.store.create_par(f"{prefix}.mp4", "write", upload_expires)
            thumb_par, thumb_url = self.store.create_par(f"{prefix}.jpg", "write", upload_expires)
            record = {
                "shareId": share_id, "installId": install_id, "mode": mode, "state": "pending",
                "lifetimeDays": lifetime_days, "sizeBytes": size_bytes, "durationSec": duration_sec,
                "width": width, "height": height,
                "videoObject": f"{prefix}.mp4", "thumbObject": f"{prefix}.jpg",
                "createdAt": _iso(now), "expiresAt": _iso(now + timedelta(days=lifetime_days)),
                "uploadExpiresAt": _iso(upload_expires), "writePars": [video_par, thumb_par], "readPars": [],
            }
            self._save(record)
        return {"shareId": share_id, "uploadUrl": video_url, "thumbnailUploadUrl": thumb_url,
                "uploadExpiresAt": record["uploadExpiresAt"]}

    def complete(self, share_id: str, install_id: str) -> dict:
        with self._lock:
            record = self._load(share_id)
            if record is None or record["installId"] != install_id or record["state"] not in LIVE:
                raise ShareError(404, "not-found", "공유를 찾을 수 없습니다")
            if record["state"] == "active":
                return self.info(record)
            size = self.store.object_size(record["videoObject"])
            if size is None:
                raise ShareError(409, "not-uploaded", "영상이 아직 올라가지 않았습니다")
            if size > self.settings.share_max_bytes:
                self._discard(record, "rejected")
                raise ShareError(413, "too-large", "올라간 영상이 크기 한도를 넘어 지웠습니다")
            for par_id in record["writePars"]:
                self.store.delete_par(par_id)
            expires = _parse(record["expiresAt"])
            video_par, video_url = self.store.create_par(record["videoObject"], "read", expires)
            record.update(state="active", sizeBytes=size, writePars=[], readPars=[video_par], videoUrl=video_url)
            if self.store.object_size(record["thumbObject"]) is not None:
                thumb_par, thumb_url = self.store.create_par(record["thumbObject"], "read", expires)
                record["readPars"].append(thumb_par)
                record["thumbUrl"] = thumb_url
            self._save(record)
            return self.info(record)

    def list_for(self, install_id: str) -> list[dict]:
        now = self.clock()
        mine = [r for r in self._all() if r["installId"] == install_id and r["state"] == "active" and self._is_live(r, now)]
        return [self.info(r) for r in sorted(mine, key=lambda r: r["createdAt"], reverse=True)]

    def delete(self, share_id: str, install_id: str) -> bool:
        with self._lock:
            record = self._load(share_id)
            if record is None or record["installId"] != install_id or record["state"] not in LIVE:
                return False
            self._discard(record, "deleted")
            return True

    def delete_install(self, install_id: str) -> bool:
        removed = False
        with self._lock:
            for record in self._all():
                if record["installId"] == install_id:
                    if record["state"] in LIVE:
                        self._discard(record, "deleted")
                    self._path(record["shareId"]).unlink(missing_ok=True)
                    removed = True
        return removed

    # ── 운영 ─────────────────────────────────────────────────────────

    def admin_list(self) -> list[dict]:
        return [
            {**self.info(r), "installId": r["installId"], "mode": r["mode"], "state": r["state"]}
            for r in sorted(self._all(), key=lambda r: r["createdAt"], reverse=True)
        ]

    def take_down(self, share_id: str) -> bool:
        with self._lock:
            record = self._load(share_id)
            if record is None:
                return False
            if record["state"] in LIVE or record["state"] == "expired":
                self._discard(record, "removed")
            return True

    def _discard(self, record: dict, state: str) -> None:
        for par_id in record.get("writePars", []) + record.get("readPars", []):
            try:
                self.store.delete_par(par_id)
            except Exception:
                log.exception("PAR 삭제 실패 %s", record["shareId"])
        for name in (record["videoObject"], record["thumbObject"]):
            try:
                self.store.delete_object(name)
            except Exception:
                log.exception("객체 삭제 실패 %s", record["shareId"])
        record.update(state=state, writePars=[], readPars=[])
        record.pop("videoUrl", None)
        record.pop("thumbUrl", None)
        self._save(record)

    def sweep(self) -> int:
        """올리다 만 공유·만료된 공유의 객체를 지우고, 끝난 기록은 만료 30일 뒤 지운다."""
        now = self.clock()
        changed = 0
        with self._lock:
            for record in self._all():
                state = record["state"]
                if state == "pending" and _parse(record["uploadExpiresAt"]) < now:
                    self._discard(record, "abandoned")
                    changed += 1
                elif state in LIVE and _parse(record["expiresAt"]) <= now:
                    self._discard(record, "expired")
                    changed += 1
                elif state not in LIVE and _parse(record["expiresAt"]) + timedelta(days=RECORD_KEEP_DAYS) < now:
                    self._path(record["shareId"]).unlink(missing_ok=True)
                    changed += 1
        return changed

    # ── 공유 페이지 ───────────────────────────────────────────────────

    def page(self, share_id: str) -> tuple[int, str]:
        record = self._load(share_id)
        if record is None or record["state"] in ("pending", "abandoned", "rejected"):
            return 404, render_gone("링크를 찾을 수 없습니다")
        if record["state"] == "removed":
            return 410, render_gone("운영자가 내린 클립입니다")
        if record["state"] != "active" or _parse(record["expiresAt"]) <= self.clock():
            return 410, render_gone("기간이 지났거나 공유한 사람이 지운 클립입니다")
        return 200, render_page(record, self.page_url(share_id))


_STYLE = (
    "body{margin:0;background:#18181b;color:#e4e4e7;font-family:system-ui,sans-serif;"
    "display:flex;flex-direction:column;align-items:center;justify-content:center;min-height:100vh}"
    "video{max-width:min(100vw,1280px);max-height:80vh;background:#000}p{color:#a1a1aa;font-size:14px}"
)
TITLE = "루미아 브리핑룸 클립"


def render_page(record: dict, page_url: str) -> str:
    e = lambda value: html.escape(str(value), quote=True)
    video = record["videoUrl"]
    tags = [
        ("og:type", "video.other"), ("og:site_name", "루미아 브리핑룸"), ("og:title", TITLE), ("og:url", page_url),
        ("og:video", video), ("og:video:url", video), ("og:video:secure_url", video), ("og:video:type", "video/mp4"),
        ("og:video:width", record["width"]), ("og:video:height", record["height"]),
    ]
    if record.get("thumbUrl"):
        tags.append(("og:image", record["thumbUrl"]))
    names = [
        ("twitter:card", "player"), ("twitter:title", TITLE), ("twitter:player", page_url),
        ("twitter:player:stream", video), ("twitter:player:stream:content_type", "video/mp4"),
        ("twitter:player:width", record["width"]), ("twitter:player:height", record["height"]),
    ]
    if record.get("thumbUrl"):
        names.append(("twitter:image", record["thumbUrl"]))
    meta = "\n".join(
        [f'<meta property="{e(k)}" content="{e(v)}">' for k, v in tags]
        + [f'<meta name="{e(k)}" content="{e(v)}">' for k, v in names]
    )
    poster = f' poster="{e(record["thumbUrl"])}"' if record.get("thumbUrl") else ""
    expires = record["expiresAt"][:10]
    return (
        f'<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
        f"<title>{TITLE}</title>\n{meta}\n<style>{_STYLE}</style></head>"
        f'<body><video src="{e(video)}"{poster} controls playsinline preload="metadata" '
        f'width="{e(record["width"])}" height="{e(record["height"])}"></video>'
        f"<p>{e(expires)} 까지 볼 수 있습니다 · 루미아 브리핑룸</p></body></html>"
    )


def render_gone(message: str) -> str:
    return (
        f'<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8"><meta name="robots" content="noindex">'
        f"<title>{TITLE}</title><style>{_STYLE}</style></head><body><p>{html.escape(message)}</p></body></html>"
    )
