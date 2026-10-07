"""게임 하나를 통째로 지우는 단 하나의 길. (pipeline.md §9 삭제 원칙)

게임 행 삭제·영상 파일 `전체 삭제`·`목록에서 완전히 삭제`·영상 게임 하나 삭제가 모두 이 함수를 거친다.
풀영상은 설정한 삭제 방식(휴지통/영구)으로, 나머지 작은 파일은 바로 지우고 `game.json` 을 맨 나중에 지운다.
지운 키는 `deleted_games` 에 남겨 앱을 켤 때 도는 복구 코드가 되살리지 못하게 한다.
"""

from __future__ import annotations

from pathlib import Path

from lumia_briefing_room.pipeline import deleted_games
from lumia_briefing_room.pipeline.delete_helper import PERMANENT, permanently_delete, remove_game_folder, send_to_recycle_bin
from lumia_briefing_room.pipeline.game_store import FULL_VIDEO

FILES_BUSY = "다른 프로그램이 파일을 사용 중이라 지우지 못했습니다(영상을 재생 중인 창이나 백신일 수 있습니다). 잠시 뒤 다시 시도해 주세요."


def remove_game(games_dir: Path, folder: Path, *, mode: str) -> None:
    """게임 폴더를 지우고 그 키를 지운 게임으로 기록한다. 파일이 사용 중이면 `PermissionError`(폴더는 그대로라 다시 지울 수 있다)."""
    video = folder / FULL_VIDEO
    if video.is_file():
        (permanently_delete if mode == PERMANENT else send_to_recycle_bin)([video])
    if folder.exists():
        remove_game_folder(folder)
    deleted_games.add(games_dir, folder.name)
