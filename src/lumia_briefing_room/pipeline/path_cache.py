"""영상 경로별 조사 결과(클립 태그·내용 지문·길이)를 기억해 두는 캐시. 서버를 다시 켜도 HDD 의 영상을 다시 읽지 않게 JSON 파일로도 둔다.

항목은 `경로 → [크기, 수정 시각(ns), 값]` 이라 파일이 바뀌면 저절로 낡은 것이 된다. `configure(None)` 이면 메모리에만 둔다(테스트·파일 없는 실행).
읽는 쪽은 `get` 으로 `(찾았는가, 값)` 을 받는다 - 값 `None`("태그 없음")도 기억할 값이다.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger("lumia_briefing_room.path_cache")

VERSION = 1


class PathCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, dict[str, list]] = {}
        self._file: Path | None = None
        self._dirty = False

    def configure(self, file: Path | None) -> None:
        """저장 파일을 정하고 있으면 읽어 온다. 깨졌거나 버전이 다른 파일은 없는 것으로 친다."""
        entries: dict[str, dict[str, list]] = {}
        if file is not None:
            try:
                raw = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raw = None
            if isinstance(raw, dict) and raw.get("version") == VERSION and isinstance(raw.get("entries"), dict):
                entries = {k: v for k, v in raw["entries"].items() if isinstance(v, dict)}
        with self._lock:
            self._entries, self._file, self._dirty = entries, file, False

    def get(self, kind: str, path: Path, stat: os.stat_result) -> tuple[bool, Any]:
        with self._lock:
            hit = self._entries.get(kind, {}).get(str(path))
        if hit and hit[0] == stat.st_size and hit[1] == stat.st_mtime_ns:
            return True, hit[2]
        return False, None

    def put(self, kind: str, path: Path, stat: os.stat_result, value: Any) -> None:
        with self._lock:
            self._entries.setdefault(kind, {})[str(path)] = [stat.st_size, stat.st_mtime_ns, value]
            self._dirty = True

    def flush(self) -> None:
        """바뀐 게 있으면 파일에 쓴다(임시 파일에 쓰고 바꿔 치기). 못 써도 캐시일 뿐이니 넘어간다."""
        with self._lock:
            if not self._dirty or self._file is None:
                return
            file = self._file
            payload = json.dumps({"version": VERSION, "entries": self._entries}, ensure_ascii=False)
            try:
                file.parent.mkdir(parents=True, exist_ok=True)
                tmp = file.with_name(file.name + ".tmp")
                tmp.write_text(payload, encoding="utf-8")
                os.replace(tmp, file)
                self._dirty = False
            except OSError:
                log.warning("경로 캐시를 저장하지 못했다: %s", file, exc_info=True)


cache = PathCache()
atexit.register(cache.flush)
