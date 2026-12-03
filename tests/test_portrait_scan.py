from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from lumia_briefing_room.pipeline import portrait_scan
from lumia_briefing_room.profiles.models import ResolutionProfile
from lumia_briefing_room.video.segments import SegmentRange
from lumia_briefing_room.video.session import RecordingSession

PROFILE = ResolutionProfile.for_resolution(2560, 1440)
VIVID = (250, 60, 40)


def _paint(frame: np.ndarray, roi_name: str, color: tuple[int, int, int]) -> None:
    roi = PROFILE.rois[roi_name]
    frame[roi.y0 : roi.y1, roi.x0 : roi.x1] = color


def _route_select_frame() -> np.ndarray:
    """실제 루트 선택 화면처럼 선택 화면 머리띠(시안색 남은 시간 + 회색 제목)도 그린다."""
    frame = np.full((1440, 2560, 3), 20, dtype=np.uint8)
    for base in ("portrait", "teammate1", "teammate2"):
        _paint(frame, base, VIVID)
        _paint(frame, f"{base}_display", VIVID)
    _paint(frame, "select_timer", (50, 180, 220))
    title = PROFILE.rois["select_title"]
    frame[title.y0 : title.y1, title.x0 : title.x1] = (35, 35, 35)
    frame[title.y0 : title.y0 + max(1, round((title.y1 - title.y0) * 0.15)), title.x0 : title.x1] = (180, 180, 180)
    return frame


def _blank_frame() -> np.ndarray:
    return np.full((1440, 2560, 3), 20, dtype=np.uint8)


def _fake_session(tmp_path: Path) -> RecordingSession:
    """`existing_segment_numbers` 가 실제로 훑을 세션 - 세그먼트 파일 존재 여부만 있으면 되므로
    빈 파일로 흉내 낸다(디코딩은 `extract_keyframe_frames` 를 몽키패치해 건너뛴다)."""
    session_dir = tmp_path / "bg_999999_20260101_000000"
    session_dir.mkdir()
    (session_dir / "init-stream0.m4s").write_bytes(b"")
    for n in range(0, 40):
        (session_dir / f"chunk-stream0-{n:05d}.m4s").write_bytes(b"")
    return RecordingSession(
        directory=session_dir,
        app_id=999999,
        start_utc=datetime(2026, 1, 1, tzinfo=timezone.utc),
        width=2560,
        height=1440,
        segment_duration_sec=3.0,
        buffer_minutes=None,
    )


def _with_route_bar(frame: np.ndarray) -> np.ndarray:
    """루트 선택(PAGE2): 맨 위 진행 막대 첫 칸이 다 차고 둘째 칸이 도는 중."""
    frame[:10] = 0
    frame[:10, 13:1273] = (0, 184, 220)
    frame[:10, 1287:1500] = (0, 184, 220)
    return frame


def test_find_match_portraits_reads_back_then_forward_in_time_order_and_keeps_the_last_route_select(
    tmp_path, monkeypatch
):
    """실측(2026-12-04): 루트 선택은 `matchStartUtc` 뒤 55~80초에 있었다(앞에 있던 경기도 있다) - 앞뒤 구간을 시간 순으로 이어
    읽고, 루트 선택의 마지막 프레임을 쓴다."""
    session = _fake_session(tmp_path)
    seg_range = SegmentRange(first=20, last=39)
    calls: list[list[int]] = []
    early, late = (250, 30, 200), (40, 200, 250)

    def fake_extract(sess, *, stream, segment_numbers, ffmpeg_path, hwaccel=None):
        calls.append(list(segment_numbers))
        for n in segment_numbers:
            if n in (19, 22):
                frame = _with_route_bar(_route_select_frame())
                _paint(frame, "portrait_display", early if n == 19 else late)
                yield (float(n * 3), frame)
            else:
                yield (float(n * 3), _blank_frame())

    monkeypatch.setattr(portrait_scan, "extract_keyframe_frames", fake_extract)

    found = portrait_scan.find_match_portraits(session, seg_range, ffmpeg_path=Path("ffmpeg"))

    assert found is not None
    assert tuple(found.me[0, 0]) == late
    assert calls[0][-1] == 19 and calls[1][0] == seg_range.first
    assert all(c == sorted(c) for c in calls), "세그먼트 추출은 항상 오름차순으로 요청한다(디코딩 순서)"


def test_find_match_portraits_stops_reading_once_the_match_has_loaded(tmp_path, monkeypatch):
    session = _fake_session(tmp_path)
    seg_range = SegmentRange(first=20, last=39)
    pulled: list[int] = []

    def fake_extract(sess, *, stream, segment_numbers, ffmpeg_path, hwaccel=None):
        for n in segment_numbers:
            pulled.append(n)
            yield (float(n * 3), _with_route_bar(_route_select_frame()) if n == 21 else _blank_frame())

    monkeypatch.setattr(portrait_scan, "extract_keyframe_frames", fake_extract)

    assert portrait_scan.find_match_portraits(session, seg_range, ffmpeg_path=Path("ffmpeg")) is not None
    assert max(pulled) < 39


def test_find_match_portraits_falls_back_to_the_character_select_page(tmp_path, monkeypatch):
    session = _fake_session(tmp_path)
    seg_range = SegmentRange(first=20, last=25)

    def fake_extract(sess, *, stream, segment_numbers, ffmpeg_path, hwaccel=None):
        for n in segment_numbers:
            yield (float(n * 3), _route_select_frame() if n == 22 else _blank_frame())

    monkeypatch.setattr(portrait_scan, "extract_keyframe_frames", fake_extract)

    found = portrait_scan.find_match_portraits(session, seg_range, ffmpeg_path=Path("ffmpeg"))

    assert found is not None
    assert found.source == "character_select"


def test_find_match_portraits_returns_none_when_neither_direction_has_it(tmp_path, monkeypatch):
    session = _fake_session(tmp_path)
    seg_range = SegmentRange(first=20, last=25)

    def fake_extract(sess, *, stream, segment_numbers, ffmpeg_path, hwaccel=None):
        for n in segment_numbers:
            yield (float(n), _blank_frame())

    monkeypatch.setattr(portrait_scan, "extract_keyframe_frames", fake_extract)

    assert portrait_scan.find_match_portraits(session, seg_range, ffmpeg_path=Path("ffmpeg")) is None
