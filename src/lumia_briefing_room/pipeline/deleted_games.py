"""사용자가 지운 게임 키 기록. 이전 버전 클립·영상 색인 통합 같은 복구 코드가 남은 조각으로 그 게임을 되살리지 않게 한다.

`games_dir/.deleted_games.txt` 에 한 줄에 키 하나. 폴더가 아니라 `list_games` 에 안 잡힌다.
게임을 지우는 곳은 전부 `game_removal.remove_game` 을 거치므로 기록도 거기서 남긴다. 같은 키의 게임이 분석으로 새로 생기면 `discard` 로 뺀다.
"""

from __future__ import annotations

from pathlib import Path

FILENAME = ".deleted_games.txt"


def load(games_dir: Path) -> set[str]:
    try:
        return {line.strip() for line in (games_dir / FILENAME).read_text(encoding="utf-8").splitlines() if line.strip()}
    except OSError:
        return set()


def add(games_dir: Path, key: str) -> None:
    games_dir.mkdir(parents=True, exist_ok=True)
    with (games_dir / FILENAME).open("a", encoding="utf-8") as f:
        f.write(key + "\n")


def discard(games_dir: Path, key: str) -> None:
    """같은 키의 게임이 새로 만들어졌을 때 지운 기록에서 뺀다(영상 게임은 다시 분석하면 같은 키가 다시 생긴다)."""
    current = load(games_dir)
    if key not in current:
        return
    current.discard(key)
    (games_dir / FILENAME).write_text("\n".join(sorted(current)) + ("\n" if current else ""), encoding="utf-8")
