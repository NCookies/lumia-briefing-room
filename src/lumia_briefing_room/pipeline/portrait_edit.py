"""사용자가 고친 초상화(풀영상의 다른 장면에서 다시 자르기·"이 캐릭터 아님"으로 비우기)와 그 잠금.

고치면 세 칸 모두 `portrait_<칸>_edit.jpg` 로 옮겨 두고 `portraitsSource="manual"` 로 잠근다. 다시 분석·초상화 소급은
`portrait_<칸>.jpg` 를 새로 쓰므로 고친 그림과 파일이 겹치지 않고, 게임 기록은 `carry_user_fields` 가 고친 이름을 잇는다.
그 게임의 클립 메타에도 같은 그림을 써서 클립 탭이 같은 초상화를 보인다.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

import numpy as np

from lumia_briefing_room.pipeline import safe_write
from lumia_briefing_room.pipeline.clip_assets import THUMBS_DIRNAME, clips_root_of, stored_asset_path
from lumia_briefing_room.pipeline.portrait_scan import PORTRAIT_SLOTS, save_portrait_image

PORTRAITS_MANUAL = "manual"


class PortraitEditError(ValueError):
    pass


def edit_name(slot: str) -> str:
    return f"portrait_{slot}_edit.jpg"


def is_locked(game: dict) -> bool:
    return game.get("portraitsSource") == PORTRAITS_MANUAL


def parse_portrait_edit(body) -> dict[str, float | None]:
    """`{칸: {"t": 초} | null}` → `{칸: 초 | None}`. None 은 비우기("이 캐릭터 아님"), 초는 풀영상 그 장면에서 다시 자르기."""
    if not isinstance(body, dict) or not body:
        raise PortraitEditError("고칠 초상화가 없습니다")
    unknown = set(body) - set(PORTRAIT_SLOTS)
    if unknown:
        raise PortraitEditError(f"없는 초상화 칸입니다: {sorted(unknown)}")
    clean: dict[str, float | None] = {}
    for slot, value in body.items():
        if value is None:
            clean[slot] = None
            continue
        t = value.get("t") if isinstance(value, dict) else None
        if not isinstance(t, (int, float)) or isinstance(t, bool) or t < 0:
            raise PortraitEditError("장면 시각이 올바르지 않습니다")
        clean[slot] = float(t)
    return clean


def lock_portraits(folder: Path, game: dict, changes: Mapping[str, np.ndarray | None], *, edited_at: str) -> dict:
    """`changes`(칸 → 새 그림, None 은 비우기)를 게임 폴더에 쓰고 `game.json` 에 넣을 값을 돌려준다.

    바꾸지 않은 칸도 지금 그림을 `_edit` 파일로 복사해 둔다 - 다시 분석이 `portrait_<칸>.jpg` 를 덮어써도 잠근 그림은 그대로다."""
    current = game.get("portraits") or {}
    names: dict[str, str | None] = {}
    for slot in PORTRAIT_SLOTS:
        target = folder / edit_name(slot)
        if slot in changes:
            picked = changes[slot]
            if picked is None:
                target.unlink(missing_ok=True)
                names[slot] = None
            else:
                save_portrait_image(picked, target)
                names[slot] = target.name
            continue
        name = current.get(slot)
        if name == target.name and target.is_file():
            names[slot] = name
        elif name and (folder / name).is_file() and safe_write.copy_file(folder / name, target):
            names[slot] = target.name
        else:
            names[slot] = None
    return {"portraits": names, "portraitsSource": PORTRAITS_MANUAL, "portraitsEditedAt": edited_at}


def carry_edited_portraits(old: dict, new: dict) -> None:
    if is_locked(old):
        new["portraits"] = dict(old.get("portraits") or {})
        new["portraitsSource"] = PORTRAITS_MANUAL
        new["portraitsEditedAt"] = old.get("portraitsEditedAt")


def sync_clip_portraits(paths: Iterable[Path], folder: Path, game: dict) -> int:
    """게임 폴더의 (고친) 초상화를 클립이 읽는 `.thumbs` 사본으로 복사하고 클립 메타가 그 사본을 가리키게 한다. 고친 클립 수를 돌려준다.

    팀원 경로는 칸 자리를 지키도록 두 칸 그대로(비운 칸은 null) 쓴다. 읽거나 쓸 수 없는 클립은 건너뛴다."""
    key = game["gameKey"]
    portraits = game.get("portraits") or {}
    copied: dict[Path, bool] = {}
    changed = 0
    for path in paths:
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(meta, dict):
            continue
        root = clips_root_of(path)
        stored: dict[str, str | None] = {}
        for slot in PORTRAIT_SLOTS:
            name = portraits.get(slot)
            target = root / THUMBS_DIRNAME / f"{key}_portrait_{slot}.jpg"
            if name and target not in copied:
                target.parent.mkdir(parents=True, exist_ok=True)
                copied[target] = safe_write.copy_file(folder / name, target)
            stored[slot] = stored_asset_path(target, root) if name and copied.get(target) else None
        meta["myCharacterPortraitPath"] = stored["me"]
        meta["teammatePortraitPaths"] = [stored["teammate1"], stored["teammate2"]]
        meta["portraitsEditedAt"] = game.get("portraitsEditedAt")
        try:
            safe_write.write_text(path, json.dumps(meta, ensure_ascii=False, indent=2))
        except OSError:
            continue
        changed += 1
    return changed
