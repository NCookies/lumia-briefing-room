import io
import json

import numpy as np
import pytest
from PIL import Image

from lumia_briefing_room.api import portrait_routes
from lumia_briefing_room.detect.types import PortraitCrops
from lumia_briefing_room.pipeline.portrait_frames import PortraitFrame

from test_api_games import KEY, client  # noqa: F401

AUTO = (250, 30, 200)
ROUTE = (40, 200, 250)
OTHER = (250, 200, 30)


def crops(color):
    image = np.full((77, 157, 3), color, np.uint8)
    return PortraitCrops(me=image, teammate1=image.copy(), teammate2=image.copy())


def color_of(content):
    return tuple(int(v) for v in np.asarray(Image.open(io.BytesIO(content)))[38, 78])


def close(a, b):
    return all(abs(x - y) <= 6 for x, y in zip(a, b))


def folder_of(client):  # noqa: F811
    return client.tmp / "games" / KEY


def game_json(client):  # noqa: F811
    return json.loads((folder_of(client) / "game.json").read_text(encoding="utf-8"))


def set_game(client, **over):  # noqa: F811
    data = {**game_json(client), **over}
    (folder_of(client) / "game.json").write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def portraits(client, monkeypatch):  # noqa: F811
    folder = folder_of(client)
    for slot in ("me", "teammate1", "teammate2"):
        Image.fromarray(np.full((77, 157, 3), AUTO, np.uint8)).save(folder / f"portrait_{slot}.jpg")
    set_game(client, portraits={s: f"portrait_{s}.jpg" for s in ("me", "teammate1", "teammate2")}, portraitsSource="route_select")
    scans, seeks = [], []
    frames = [PortraitFrame(t=40.0, page="character_select", crops=crops(OTHER)), PortraitFrame(t=70.5, page="route_select", crops=crops(ROUTE))]
    monkeypatch.setattr(portrait_routes, "scan_full_video", lambda video, **kw: scans.append(video.name) or frames)
    monkeypatch.setattr(portrait_routes, "crops_at", lambda video, t, **kw: seeks.append(t) or {40.0: crops(OTHER), 70.5: crops(ROUTE)}.get(t))
    client.scans, client.seeks = scans, seeks
    return client


def save_clip(client):  # noqa: F811
    clip_id = client.post(f"/api/games/{KEY}/candidates/{KEY}_01/save").json()["clipId"]
    return clip_id


def test_frames_of_the_select_screen_are_listed_from_the_full_video(portraits):
    body = portraits.get(f"/api/games/{KEY}/portrait-frames").json()

    assert body == {"frames": [{"t": 40.0, "page": "character_select"}, {"t": 70.5, "page": "route_select"}]}
    assert portraits.scans == ["full.mp4"]


def test_a_listed_frame_serves_its_crops_without_reading_the_video_again(portraits):
    portraits.get(f"/api/games/{KEY}/portrait-frames")

    resp = portraits.get(f"/api/games/{KEY}/portrait-frames/teammate1", params={"t": 40.0})

    assert resp.headers["content-type"] == "image/jpeg" and close(color_of(resp.content), OTHER)
    assert portraits.seeks == []


def test_a_frame_that_is_not_cached_is_read_from_the_video(portraits):
    resp = portraits.get(f"/api/games/{KEY}/portrait-frames/me", params={"t": 70.5})

    assert close(color_of(resp.content), ROUTE) and portraits.seeks == [70.5]
    assert portraits.get(f"/api/games/{KEY}/portrait-frames/me", params={"t": 1.0}).status_code == 400
    assert portraits.get(f"/api/games/{KEY}/portrait-frames/enemy", params={"t": 70.5}).status_code == 404


def test_recutting_one_slot_and_clearing_another_locks_the_portraits(portraits):
    portraits.get(f"/api/games/{KEY}/portrait-frames")

    body = portraits.post(f"/api/games/{KEY}/portraits", json={"teammate1": {"t": 40.0}, "teammate2": None}).json()

    assert body["portraitsSource"] == "manual" and body["portraitsEditedAt"]
    assert body["portraits"] == {"me": "portrait_me_edit.jpg", "teammate1": "portrait_teammate1_edit.jpg", "teammate2": None}
    saved = game_json(portraits)
    assert saved["portraits"] == body["portraits"] and saved["portraitsSource"] == "manual"
    shown = portraits.get(f"/api/games/{KEY}/asset/portrait_teammate1_edit.jpg")
    assert close(color_of(shown.content), OTHER)
    assert close(color_of(portraits.get(f"/api/games/{KEY}/asset/portrait_me_edit.jpg").content), AUTO)


def test_a_cleared_slot_is_not_refilled_from_the_old_file(portraits):
    portraits.post(f"/api/games/{KEY}/portraits", json={"me": None})

    (game,) = portraits.get("/api/games").json()["games"]
    assert game["portraits"]["me"] is None
    assert portraits.get(f"/api/games/{KEY}").json()["portraits"]["me"] is None


def test_the_edit_reaches_clips_made_before_and_after_it(portraits):
    before = save_clip(portraits)

    portraits.post(f"/api/games/{KEY}/portraits", json={"me": {"t": 70.5}, "teammate1": None})

    clip = portraits.get(f"/api/clips/{before}").json()
    assert clip["teammatePortraitPaths"][0] is None and clip["portraitsEditedAt"]
    assert close(color_of(portraits.get(f"/api/clips/{before}/character-portrait/me").content), ROUTE)
    assert portraits.get(f"/api/clips/{before}/character-portrait/teammate1").status_code == 404
    assert close(color_of(portraits.get(f"/api/clips/{before}/character-portrait/teammate2").content), AUTO)

    after = portraits.post(f"/api/games/{KEY}/candidates/{KEY}_02/save").json()["clipId"]
    assert close(color_of(portraits.get(f"/api/clips/{after}/character-portrait/me").content), ROUTE)
    assert portraits.get(f"/api/clips/{after}/character-portrait/teammate1").status_code == 404


def test_clearing_works_without_a_full_video_but_recutting_does_not(portraits):
    (folder_of(portraits) / "full.mp4").unlink()

    assert portraits.get(f"/api/games/{KEY}/portrait-frames").status_code == 409
    assert portraits.post(f"/api/games/{KEY}/portraits", json={"me": {"t": 70.5}}).status_code == 409
    resp = portraits.post(f"/api/games/{KEY}/portraits", json={"teammate2": None})
    assert resp.status_code == 200 and resp.json()["portraits"]["teammate2"] is None


def test_cobalt_games_have_no_portraits_to_fix(portraits):
    set_game(portraits, gameMode="cobalt")

    assert portraits.get(f"/api/games/{KEY}/portrait-frames").status_code == 400
    assert portraits.post(f"/api/games/{KEY}/portraits", json={"me": None}).status_code == 400


def test_a_bad_edit_changes_nothing(portraits):
    assert portraits.post(f"/api/games/{KEY}/portraits", json={"me": {"t": -3}}).status_code == 400
    assert portraits.post(f"/api/games/{KEY}/portraits", json={}).status_code == 400
    assert game_json(portraits)["portraitsSource"] == "route_select"
