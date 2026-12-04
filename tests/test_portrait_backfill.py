import json

import numpy as np
from PIL import Image

from lumia_briefing_room.detect.types import PortraitCrops
from lumia_briefing_room.pipeline.portrait_backfill import backfill_game_portraits, needs_portraits

KEY = "20261203_165110"
START = "2026-12-03T16:51:10.925000Z"
PLAYED = (40, 200, 250)
FIRST_PICK = (250, 30, 200)


def crops(color=PLAYED, source="route_select"):
    image = np.full((77, 157, 3), color, np.uint8)
    return PortraitCrops(me=image, teammate1=image.copy(), teammate2=image.copy(), source=source)


def make_game(games, key=KEY, *, video=True, mode="battle_royale", **extra):
    folder = games / key
    folder.mkdir(parents=True)
    portraits = {}
    for slot in ("me", "teammate1", "teammate2"):
        Image.fromarray(np.full((77, 157, 3), FIRST_PICK, np.uint8)).save(folder / f"portrait_{slot}.jpg")
        portraits[slot] = f"portrait_{slot}.jpg"
    (folder / "game.json").write_text(json.dumps({
        "gameKey": key, "source": "steam", "sessionDir": "s1", "matchStartUtc": START, "gameMode": mode,
        "portraits": portraits, **extra,
    }), encoding="utf-8")
    if video:
        (folder / "full.mp4").write_bytes(b"x")
    return folder


def read_game(games, key=KEY):
    return json.loads((games / key / "game.json").read_text(encoding="utf-8"))


def pixel(path):
    return tuple(int(v) for v in np.asarray(Image.open(path))[38, 78])


def close(a, b):
    return all(abs(x - y) <= 6 for x, y in zip(a, b))


def test_games_cut_on_the_route_select_page_are_not_targets():
    assert needs_portraits({})
    assert needs_portraits({"portraitsSource": "character_select"})
    assert not needs_portraits({"portraitsSource": "route_select"})


def test_recuts_the_portraits_of_an_old_game_from_its_full_video(tmp_path):
    games = tmp_path / "games"
    folder = make_game(games)
    seen = []

    report = backfill_game_portraits(games, None, find=lambda video: seen.append(video.name) or crops())

    assert seen == ["full.mp4"] and report.filled == 1
    game = read_game(games)
    assert game["portraitsSource"] == "route_select"
    assert game["portraits"]["me"] == "portrait_me.jpg"
    assert close(pixel(folder / "portrait_me.jpg"), PLAYED)


def test_also_replaces_the_copies_that_the_game_clips_show(tmp_path):
    games, clips = tmp_path / "games", tmp_path / "clips"
    make_game(games)
    thumbs = clips / ".thumbs"
    thumbs.mkdir(parents=True)
    for slot in ("me", "teammate1", "teammate2"):
        Image.fromarray(np.full((77, 157, 3), FIRST_PICK, np.uint8)).save(thumbs / f"{KEY}_portrait_{slot}.jpg")
    (clips / "c1.json").write_text(json.dumps({
        "sessionDir": "s1", "matchStartUtc": START,
        "myCharacterPortraitPath": f".thumbs/{KEY}_portrait_me.jpg",
        "teammatePortraitPaths": [f".thumbs/{KEY}_portrait_teammate1.jpg", f".thumbs/{KEY}_portrait_teammate2.jpg"],
    }), encoding="utf-8")
    (clips / "other.json").write_text(json.dumps({"sessionDir": "s1", "matchStartUtc": "2026-12-03T15:00:00Z"}), encoding="utf-8")

    report = backfill_game_portraits(games, clips, find=lambda video: crops())

    assert report.clips == 3
    assert close(pixel(thumbs / f"{KEY}_portrait_me.jpg"), PLAYED)


def test_keeps_the_old_portraits_when_the_select_screen_is_not_found(tmp_path):
    games = tmp_path / "games"
    folder = make_game(games)

    report = backfill_game_portraits(games, None, find=lambda video: None)

    assert report.not_found == 1
    assert close(pixel(folder / "portrait_me.jpg"), FIRST_PICK)
    assert "portraitsSource" not in read_game(games)


def test_skips_route_select_games_unless_forced_and_never_touches_cobalt(tmp_path):
    games = tmp_path / "games"
    make_game(games, portraitsSource="route_select")
    make_game(games, "20261203_154607", mode="cobalt")
    seen = []

    def find(video):
        seen.append(video.parent.name)
        return crops()

    assert backfill_game_portraits(games, None, find=find).skipped == 2
    assert seen == []
    assert backfill_game_portraits(games, None, find=find, force=True).filled == 1
    assert seen == [KEY]


def test_only_the_given_keys_and_games_without_full_video_are_reported(tmp_path):
    games = tmp_path / "games"
    make_game(games, video=False)
    make_game(games, "20261203_154607")
    notes = []

    report = backfill_game_portraits(
        games, None, find=lambda video: crops(), keys=[KEY], on_game=lambda key, text: notes.append(key)
    )

    assert report.no_video == 1 and report.filled == 0
    assert notes == [KEY]


def test_games_whose_portraits_the_user_fixed_are_never_recut(tmp_path):
    games = tmp_path / "games"
    make_game(games, portraitsSource="manual")

    report = backfill_game_portraits(games, None, find=lambda video: crops(), force=True)

    assert report.filled == 0 and report.skipped == 1
    assert not needs_portraits({"portraitsSource": "manual"})
