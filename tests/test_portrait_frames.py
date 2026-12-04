import subprocess

import numpy as np

from lumia_briefing_room.detect.types import PortraitCrops
from lumia_briefing_room.pipeline.portrait_frames import crops_at, pick_frames, scan_full_video, thin
from conftest import FFMPEG_PATH, requires_ffmpeg


def frame(value):
    return np.full((4, 4, 3), value, np.uint8)


def crop(f):
    return PortraitCrops(me=f[:2, :2], teammate1=f[:2, 2:], teammate2=f[2:, :2])


def test_thin_keeps_everything_under_the_limit():
    assert thin([1, 2, 3], 5) == [1, 2, 3]


def test_thin_spreads_evenly_and_keeps_both_ends():
    picked = thin(list(range(20)), 5)

    assert len(picked) == 5 and picked[0] == 0 and picked[-1] == 19
    assert picked == sorted(picked)


def test_thin_keeps_the_must_keep_item():
    picked = thin(list(range(20)), 4, keep=lambda x: x == 7)

    assert 7 in picked and len(picked) == 4


def test_only_select_screen_frames_with_filled_cards_are_offered():
    pages = {10: None, 20: "character_select", 30: "route_select", 40: None}
    frames = [(float(v), frame(v)) for v in pages]

    picked = pick_frames(frames, classify=lambda f: pages[int(f[0, 0, 0])], crop=crop)

    assert [(p.t, p.page) for p in picked] == [(20.0, "character_select"), (30.0, "route_select")]
    assert int(picked[1].crops.me[0, 0, 0]) == 30


def test_the_last_route_select_frame_is_always_offered():
    pages = {v: "character_select" for v in range(1, 30)} | {30: "route_select", 31: "route_select"}
    frames = [(float(v), frame(v)) for v in pages]

    picked = pick_frames(frames, classify=lambda f: pages[int(f[0, 0, 0])], crop=crop, limit=4)

    assert len(picked) == 4 and 31.0 in [p.t for p in picked]


def test_without_any_select_screen_every_frame_is_offered_as_a_guess():
    frames = [(float(v), frame(v)) for v in range(10)]

    picked = pick_frames(frames, classify=lambda f: None, crop=crop, limit=3)

    assert len(picked) == 3 and picked[0].t == 0.0 and picked[-1].t == 9.0
    assert all(p.page is None for p in picked)


@requires_ffmpeg
def test_scans_a_real_video_and_recuts_the_portraits_at_a_chosen_time(tmp_path):
    video = tmp_path / "full.mp4"
    subprocess.run(
        [str(FFMPEG_PATH), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=4",
         "-c:v", "mpeg4", "-g", "10", str(video)],
        check=True,
    )

    picked = scan_full_video(video, ffmpeg_path=FFMPEG_PATH)

    assert len(picked) >= 3 and all(p.page is None for p in picked)
    again = crops_at(video, picked[1].t, ffmpeg_path=FFMPEG_PATH)
    assert again is not None and again.me.shape == picked[1].crops.me.shape
    assert np.abs(again.me.astype(int) - picked[1].crops.me.astype(int)).mean() < 8
