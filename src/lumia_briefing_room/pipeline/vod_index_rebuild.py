"""영상 파일(다시보기)의 색인을 원본·색인이 없어도 잃지 않게 지킨다.

색인(`.vods/<id>.json`)이 사라져도 게임 기록(`game.json`)에는 영상 경로·스트리머·게임 요약이 남아 있다 - 목록에서 그 영상이 빠지면 화면이
ID 를 제목으로 보이고 이름·날짜를 못 고치므로, 색인이 없는 영상은 게임 기록으로 다시 만든다. 또 날짜는 원본 파일의 수정 시각에서 읽으니
원본이 지워져도 남도록 색인에 `fileMtime` 으로 적어 둔다. 둘 다 앱이 켜질 때 한 번 돈다.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

from lumia_briefing_room.pipeline.game_candidates import all_candidates
from lumia_briefing_room.pipeline.game_files import has_full_video, list_games
from lumia_briefing_room.pipeline.vod_store import index_path, load_index, save_index

log = logging.getLogger("lumia_briefing_room.vod_index_rebuild")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _game_summary(games_dir: Path, game: dict) -> dict:
    key = game["gameKey"]
    start, end = game.get("vodStartSec"), game.get("vodEndSec")
    full = game.get("fullVideo") if isinstance(game.get("fullVideo"), dict) else None
    full_start = full.get("offsetSec") if full else start
    full_end = full_start + full["durationSec"] if full and full.get("durationSec") is not None and full_start is not None else end
    result = game.get("matchResult")
    return {
        "index": game.get("vodGameIndex"), "gameKey": key, "startSec": start, "endSec": end,
        "fullStartSec": full_start, "fullEndSec": full_end, "fullVideo": full is not None and has_full_video(games_dir, key),
        "kFinal": game.get("matchKills"), "aFinal": game.get("matchAssists"), "gameMode": game.get("gameMode"),
        "result": {**result, "imagePath": None} if isinstance(result, dict) else None,
        "clipIds": sorted({(c.get("user") or {}).get("savedClipId") for c in all_candidates(game)} - {None}),
    }


def rebuild_missing_indexes(library_vod: Path, games_vod: Path) -> list[str]:
    """색인이 없는데 게임 기록이 남은 영상의 색인을 만든다. 만든 영상 ID 목록."""
    by_vod: dict[str, list[dict]] = {}
    for game in list_games(games_vod):
        vid = game.get("vodId")
        if vid and game.get("gameKey") and game.get("vodGameIndex") is not None:
            by_vod.setdefault(vid, []).append(game)
    rebuilt: list[str] = []
    for vid, games in sorted(by_vod.items()):
        if index_path(library_vod, vid).exists():
            continue
        games.sort(key=lambda g: g["vodGameIndex"])
        summaries = [_game_summary(games_vod, g) for g in games]
        first = games[0]
        index = {
            "id": vid, "width": first.get("sourceWidth"), "height": first.get("sourceHeight"),
            "streamer": next((g["streamer"] for g in games if g.get("streamer")), None),
            "status": "done", "error": None, "errorKind": None, "updatedAt": _now_iso(), "rebuiltFromGames": True,
            "games": summaries, "clips": sorted({c for s in summaries for c in s["clipIds"]}),
        }
        path = next((g["vodFile"] for g in games if g.get("vodFile")), None)
        if path:
            index["path"] = path
        save_index(library_vod, index)
        rebuilt.append(vid)
    return rebuilt


def remember_file_mtimes(library_vod: Path) -> int:
    """색인에 원본 파일의 수정 시각이 없으면 지금 파일에서 읽어 적는다(원본이 없는 영상은 건너뛴다). 적은 색인 수."""
    folder = library_vod / ".vods"
    if not folder.is_dir():
        return 0
    written = 0
    for file in sorted(folder.glob("*.json")):
        try:
            index = load_index(library_vod, file.stem)
            if not index or "fileMtime" in index or not index.get("path"):
                continue
            index["fileMtime"] = Path(index["path"]).stat().st_mtime
            save_index(library_vod, index)
            written += 1
        except (OSError, ValueError):
            continue
    return written
