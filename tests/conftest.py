from __future__ import annotations

import os
import shutil
import struct
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest



def _isolate_user_data_dirs() -> None:
    """테스트가 실제 사용자 폴더(로그·outbox·설정)에 쓰지 않게 한다. 예전에는 테스트 실행이 진짜 app.log 에 트레이스백을 남겼다.
    설정 기본 경로가 import 때 정해지므로 lumia_briefing_room 을 import 하기 전에 바꾼다."""
    import atexit
    import tempfile

    root = Path(tempfile.mkdtemp(prefix="lumia_test_appdata_"))
    (root / "Local").mkdir()
    (root / "Roaming").mkdir()
    os.environ["LOCALAPPDATA"] = str(root / "Local")
    os.environ["APPDATA"] = str(root / "Roaming")
    atexit.register(shutil.rmtree, root, ignore_errors=True)


_isolate_user_data_dirs()

from lumia_briefing_room.config import discover_ffmpeg  # noqa: E402


def _prefer_full_ffmpeg_for_tests() -> None:
    """테스트는 libx264 가 있는 개발용 ffmpeg 를 쓴다.

    배포용으로 받아 둔 `vendor/ffmpeg` 는 LGPL 빌드라 libx264 가 없는데, 합성 녹화를 만드는
    픽스처가 그것을 쓴다(실제 스팀 녹화를 흉내내려면 GOP 를 지정한 H.264 가 필요하다).
    `discover_ffmpeg()` 가 번들을 먼저 고르므로, PATH 의 전체 빌드를 LUMIA_FFMPEG 로 지정해
    테스트에서만 그쪽을 보게 한다. 제품 코드의 탐색 순서는 그대로다.
    """
    if os.environ.get("LUMIA_FFMPEG"):
        return
    found = shutil.which("ffmpeg")
    if not found:
        return
    encoders = subprocess.run([found, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    if "libx264" in encoders:
        os.environ["LUMIA_FFMPEG"] = found


_prefer_full_ffmpeg_for_tests()

FFMPEG_PATH = discover_ffmpeg()

requires_ffmpeg = pytest.mark.skipif(FFMPEG_PATH is None, reason="ffmpeg를 찾을 수 없다")


@pytest.fixture
def ffmpeg_path() -> Path | None:
    return FFMPEG_PATH


@pytest.fixture(autouse=True)
def _per_test_local_appdata(tmp_path_factory, monkeypatch):
    """클립 정보(library)가 앱 데이터 폴더에 놓이므로 테스트마다 따로 둔다 - 테스트끼리 클립이 섞이지 않게."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path_factory.mktemp("local_appdata")))


@pytest.fixture(autouse=True)
def _fresh_path_cache():
    """경로별 조사 캐시(태그·지문·길이)를 테스트마다 비우고 파일 없이 메모리에만 둔다 - 앞 테스트의 결과가 새지 않게."""
    from lumia_briefing_room.pipeline.path_cache import cache

    cache.configure(None)
    yield
    cache.configure(None)


@pytest.fixture(autouse=True)
def _no_real_recycle_bin(monkeypatch):
    """`delete_helper.send_to_recycle_bin()` 이 실제 Windows 휴지통을 건드리지 않게 한다.

    기본 삭제 방식이 휴지통이라 몰래 실행되는 테스트가 실제 PC 휴지통에 임시 파일을 쌓지
    않도록, 파일을 그냥 지우는 가짜로 바꾼다(대부분의 테스트는 "파일이 사라졌다"만 확인하므로
    영향이 없다). 휴지통 호출 자체를 확인하는 테스트는 각자 다시 monkeypatch 한다."""
    from lumia_briefing_room.pipeline import delete_helper

    def fake_send2trash(path):
        Path(path).unlink(missing_ok=True)

    monkeypatch.setattr(delete_helper, "_send2trash", fake_send2trash)


@pytest.fixture
def make_synthetic_session():
    """테스트가 tmp_path 와 함께 호출할 세션 빌더 함수를 넘긴다."""
    return build_synthetic_session


def render_digit_alpha(
    digit: int, *, height: int = 17, width: int = 12
) -> np.ndarray:
    """숫자 하나를 실제 폰트 안티에일리어싱으로 렌더링해 알파(0~1) 맵으로 낸다.

    real 게임 폰트는 아니지만, 안티에일리어싱된 글자 모양·매칭 알고리즘을
    실제 폰트 없이도 진짜와 가깝게 검증할 수 있다.
    """
    canvas = np.zeros((height, width), dtype=np.uint8)
    cv2.putText(
        canvas, str(digit), (1, height - 2), cv2.FONT_HERSHEY_SIMPLEX,
        0.5, 255, 1, cv2.LINE_AA,
    )
    return canvas.astype(np.float32) / 255.0


def compose_alpha(alpha: np.ndarray, background: tuple[int, int, int]) -> np.ndarray:
    """알파 맵을 배경색 위에 합성해 RGB 크롭(uint8)을 만든다."""
    bg = np.array(background, dtype=np.float32)
    a = alpha[..., None]
    composed = a * 255.0 + (1 - a) * bg
    return np.clip(composed, 0, 255).astype(np.uint8)


@pytest.fixture
def render_digit():
    return render_digit_alpha


@pytest.fixture
def compose():
    return compose_alpha


def _read_top_level_boxes(data: bytes) -> list[tuple[bytes, int, int]]:
    boxes = []
    i = 0
    while i < len(data):
        size = struct.unpack(">I", data[i : i + 4])[0]
        boxtype = data[i + 4 : i + 8]
        if size == 0:
            size = len(data) - i
        boxes.append((boxtype, i, size))
        i += size
    return boxes


def build_synthetic_session(
    tmp_path: Path,
    *,
    width: int = 64,
    height: int = 48,
    fps: int = 10,
    segment_frames: int = 10,
    num_segments: int = 5,
    app_id: int = 999999,
    start_utc: datetime = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc),
) -> Path:
    """ffmpeg 로 실제 fMP4 를 만들어 init/chunk 파일로 쪼갠 뒤,
    RecordingSession.load() 가 읽을 수 있는 세션 폴더를 구성한다.

    -movflags frag_keyframe 는 키프레임마다 새 fragment(moof+mdat)를 만든다.
    -g/-keyint_min 을 segment_frames 로 고정하면 fragment 1개 = 세그먼트 1개가 된다
    (research.md §2.2: 실제 스팀 녹화도 세그먼트당 키프레임 1개, 3.000초 간격).
    """
    if FFMPEG_PATH is None:
        raise RuntimeError("ffmpeg를 찾을 수 없다")

    total_frames = segment_frames * num_segments

    raw_mp4 = tmp_path / "_raw.mp4"
    subprocess.run(
        [
            str(FFMPEG_PATH),
            "-hide_banner",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={width}x{height}:rate={fps}",
            "-frames:v",
            str(total_frames),
            "-an",
            "-c:v",
            "libx264",
            "-g",
            str(segment_frames),
            "-keyint_min",
            str(segment_frames),
            "-sc_threshold",
            "0",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "frag_keyframe+empty_moov+default_base_moof",
            str(raw_mp4),
        ],
        check=True,
        capture_output=True,
    )

    data = raw_mp4.read_bytes()
    boxes = _read_top_level_boxes(data)

    first_moof = next(i for i, (t, _, _) in enumerate(boxes) if t == b"moof")
    init_bytes = data[: boxes[first_moof][1]]

    fragments: list[bytes] = []
    i = first_moof
    while i < len(boxes) and boxes[i][0] == b"moof":
        moof_type, moof_offset, moof_size = boxes[i]
        mdat_type, mdat_offset, mdat_size = boxes[i + 1]
        assert mdat_type == b"mdat"
        fragments.append(data[moof_offset : mdat_offset + mdat_size])
        i += 2

    assert len(fragments) == num_segments, (
        f"예상 세그먼트 {num_segments}개, 실제 {len(fragments)}개"
    )

    folder_name = f"bg_{app_id}_{start_utc:%Y%m%d}_{start_utc:%H%M%S}"
    session_dir = tmp_path / folder_name
    session_dir.mkdir()

    (session_dir / "init-stream0.m4s").write_bytes(init_bytes)
    for n, frag in enumerate(fragments, start=1):
        (session_dir / f"chunk-stream0-{n:05d}.m4s").write_bytes(frag)

    segment_duration_sec = segment_frames / fps
    mpd = f"""<?xml version="1.0" encoding="utf-8"?>
<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"
     type="dynamic"
     availabilityStartTime="{start_utc:%Y-%m-%dT%H:%M:%S}Z"
     timeShiftBufferDepth="PT2H0M0.0S"
     maxSegmentDuration="PT{segment_duration_sec}S">
    <Period id="0" start="PT0.0S">
        <AdaptationSet id="0" contentType="video" maxWidth="{width}" maxHeight="{height}">
            <Representation id="0" mimeType="video/mp4" width="{width}" height="{height}">
                <SegmentTemplate timescale="1000000" duration="{int(segment_duration_sec * 1_000_000)}"
                                 initialization="init-stream$RepresentationID$.m4s"
                                 media="chunk-stream$RepresentationID$-$Number%05d$.m4s"
                                 startNumber="1"/>
            </Representation>
        </AdaptationSet>
    </Period>
</MPD>"""
    (session_dir / "session.mpd").write_text(mpd, encoding="utf-8")

    return session_dir
