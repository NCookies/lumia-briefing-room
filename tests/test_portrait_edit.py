import json

import numpy as np
import pytest
from PIL import Image

from lumia_briefing_room.pipeline.game_edit import carry_user_fields
from lumia_briefing_room.pipeline.portrait_edit import (
    PortraitEditError,
    is_locked,
    lock_portraits,
    parse_portrait_edit,
    sync_clip_portraits,
)

KEY = "20261203_165110"
AUTO = (250, 30, 200)
PICKED = (40, 200, 250)


def image(color):
    return np.full((77, 157, 3), color, np.uint8)


def pixel(path):
    return tuple(int(v) for v in np.asarray(Image.open(path))[38, 78])


def close(a, b):
    return all(abs(x - y) <= 6 for x, y in zip(a, b))


def make_folder(tmp_path):
    folder = tmp_path / "games" / KEY
    folder.mkdir(parents=True)
    for slot in ("me", "teammate1", "teammate2"):
        Image.fromarray(image(AUTO)).save(folder / f"portrait_{slot}.jpg")
    game = {"gameKey": KEY, "portraits": {s: f"portrait_{s}.jpg" for s in ("me", "teammate1", "teammate2")}, "portraitsSource": "route_select"}
    return folder, game


def test_parse_accepts_a_time_to_recut_from_or_null_to_clear():
    assert parse_portrait_edit({"me": {"t": 41.5}, "teammate2": None}) == {"me": 41.5, "teammate2": None}


@pytest.mark.parametrize("body", [{}, {"enemy": None}, {"me": {"t": -1}}, {"me": {"t": "a"}}, {"me": 3}, [], {"me": {"t": True}}])
def test_parse_rejects_anything_else(body):
    with pytest.raises(PortraitEditError):
        parse_portrait_edit(body)


def test_locking_writes_picked_crops_clears_and_copies_the_rest_to_edit_files(tmp_path):
    folder, game = make_folder(tmp_path)

    fields = lock_portraits(folder, game, {"me": image(PICKED), "teammate2": None}, edited_at="2026-12-04T10:00:00Z")

    assert fields == {
        "portraits": {"me": "portrait_me_edit.jpg", "teammate1": "portrait_teammate1_edit.jpg", "teammate2": None},
        "portraitsSource": "manual",
        "portraitsEditedAt": "2026-12-04T10:00:00Z",
    }
    assert close(pixel(folder / "portrait_me_edit.jpg"), PICKED)
    assert close(pixel(folder / "portrait_teammate1_edit.jpg"), AUTO)
    assert not (folder / "portrait_teammate2_edit.jpg").exists()
    assert close(pixel(folder / "portrait_me.jpg"), AUTO)


def test_a_second_edit_keeps_the_first_edits(tmp_path):
    folder, game = make_folder(tmp_path)
    game.update(lock_portraits(folder, game, {"teammate2": None}, edited_at="a"))

    game.update(lock_portraits(folder, game, {"teammate1": image(PICKED)}, edited_at="b"))

    assert game["portraits"]["teammate2"] is None
    assert close(pixel(folder / "portrait_me_edit.jpg"), AUTO)
    assert close(pixel(folder / "portrait_teammate1_edit.jpg"), PICKED)


def test_clearing_an_edited_slot_removes_its_edit_file(tmp_path):
    folder, game = make_folder(tmp_path)
    game.update(lock_portraits(folder, game, {"me": image(PICKED)}, edited_at="a"))

    game.update(lock_portraits(folder, game, {"me": None}, edited_at="b"))

    assert game["portraits"]["me"] is None and not (folder / "portrait_me_edit.jpg").exists()


def test_a_slot_whose_file_is_gone_stays_empty(tmp_path):
    folder, game = make_folder(tmp_path)
    (folder / "portrait_teammate1.jpg").unlink()

    fields = lock_portraits(folder, game, {"me": None}, edited_at="a")

    assert fields["portraits"]["teammate1"] is None


def test_is_locked():
    assert is_locked({"portraitsSource": "manual"})
    assert not is_locked({"portraitsSource": "route_select"}) and not is_locked({})


def test_re_analysis_keeps_the_edited_portraits_over_new_ones():
    old = {"portraits": {"me": "portrait_me_edit.jpg", "teammate1": None, "teammate2": "portrait_teammate2_edit.jpg"},
           "portraitsSource": "manual", "portraitsEditedAt": "a"}
    new = {"portraits": {s: f"portrait_{s}.jpg" for s in ("me", "teammate1", "teammate2")}, "portraitsSource": "route_select"}

    carry_user_fields(old, new)

    assert new["portraits"] == old["portraits"] and new["portraitsSource"] == "manual" and new["portraitsEditedAt"] == "a"


def test_carrying_an_unedited_game_leaves_new_portraits_alone():
    new = {"portraits": {"me": "portrait_me.jpg"}, "portraitsSource": "route_select"}

    carry_user_fields({"portraits": {"me": "x.jpg"}, "portraitsSource": "character_select"}, new)

    assert new["portraits"] == {"me": "portrait_me.jpg"} and new["portraitsSource"] == "route_select"


def write_clip(clips, clip_id, **meta):
    path = clips / f"{clip_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"id": clip_id, **meta}), encoding="utf-8")
    return path


def test_clips_of_the_game_get_the_edited_portraits(tmp_path):
    folder, game = make_folder(tmp_path)
    clips = tmp_path / "clips"
    thumbs = clips / ".thumbs"
    thumbs.mkdir(parents=True)
    Image.fromarray(image(AUTO)).save(thumbs / f"{KEY}_portrait_me.jpg")
    old = write_clip(clips, "c1", myCharacterPortraitPath=f".thumbs/{KEY}_portrait_me.jpg", teammatePortraitPaths=[".thumbs/x_t2.jpg"])
    bare = write_clip(clips, "c2")
    game.update(lock_portraits(folder, game, {"me": image(PICKED), "teammate1": None}, edited_at="2026-12-04T10:00:00Z"))

    sync_clip_portraits([old, bare], folder, game)

    for path in (old, bare):
        meta = json.loads(path.read_text(encoding="utf-8"))
        assert meta["myCharacterPortraitPath"] == f".thumbs/{KEY}_portrait_me.jpg"
        assert meta["teammatePortraitPaths"] == [None, f".thumbs/{KEY}_portrait_teammate2.jpg"]
        assert meta["portraitsEditedAt"] == "2026-12-04T10:00:00Z"
    assert close(pixel(thumbs / f"{KEY}_portrait_me.jpg"), PICKED)
    assert close(pixel(thumbs / f"{KEY}_portrait_teammate2.jpg"), AUTO)


def test_clips_in_the_trash_folder_write_copies_next_to_the_live_clips(tmp_path):
    folder, game = make_folder(tmp_path)
    clips = tmp_path / "clips"
    trashed = write_clip(clips / ".trash", "c3")
    game.update(lock_portraits(folder, game, {"me": image(PICKED)}, edited_at="a"))

    sync_clip_portraits([trashed], folder, game)

    assert (clips / ".thumbs" / f"{KEY}_portrait_me.jpg").is_file()


def test_unreadable_clip_metadata_is_skipped(tmp_path):
    folder, game = make_folder(tmp_path)
    broken = tmp_path / "clips" / "bad.json"
    broken.parent.mkdir(parents=True)
    broken.write_text("{", encoding="utf-8")
    game.update(lock_portraits(folder, game, {"me": None}, edited_at="a"))

    sync_clip_portraits([broken, tmp_path / "clips" / "missing.json"], folder, game)

    assert broken.read_text(encoding="utf-8") == "{"
