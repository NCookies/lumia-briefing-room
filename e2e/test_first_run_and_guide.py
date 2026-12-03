"""첫 실행 화면과 사용 안내 — 문구·경고 상자·시작 버튼 조건."""

import re

from playwright.sync_api import expect


def _first_run(world, launch, page, *, recording: bool, retention: dict | None = None):
    world.seed_default_games()
    folder = world.add_recording() if recording else world.steam_recording
    extra = {
        "paths": {"steamRecording": str(folder)},
        "retention": retention or {"autoCleanEnabled": True, "maxTotalGb": 50.0},
    }
    server = launch(consented=False, extra_config=extra)
    page.goto(server.url)
    page.wait_for_load_state("networkidle")
    return server


def test_F01_first_run_all_good_shows_compact_lines_and_start_is_enabled_without_any_checkbox(go, page, world, launch, shot):
    _first_run(world, launch, page, recording=True)
    expect(page.get_by_text(re.compile("스팀 녹화 폴더를 찾았습니다"))).to_be_visible()
    expect(page.get_by_text("저장 위치", exact=True)).to_be_visible()
    expect(page.get_by_text("최대 50GB까지 쓰고, 넘으면 오래된 것부터 자동으로 정리합니다.")).to_be_visible()
    expect(page.get_by_text(re.compile("확인했습니다"))).to_have_count(0)
    expect(page.get_by_text(re.compile(r"^\d\. "))).to_have_count(0)
    expect(page.get_by_text("선택 기능 (모두 꺼짐)")).to_be_visible()
    expect(page.get_by_test_id("resolution-line")).to_have_count(0)
    expect(page.get_by_text(re.compile("사용 방법 미리 보기"))).to_have_count(0)
    expect(page.get_by_role("button", name=re.compile("시작하기"))).to_be_enabled()
    shot("first_run")


def test_F04_first_run_cap_can_be_changed_on_the_screen(go, page, world, launch, shot):
    server = _first_run(world, launch, page, recording=True)
    page.get_by_test_id("disk-notice").get_by_role("button", name="변경").click()
    page.get_by_label("최대 용량(GB)").fill("80")
    page.get_by_role("button", name="저장", exact=True).click()
    expect(page.get_by_text("최대 80GB까지 쓰고, 넘으면 오래된 것부터 자동으로 정리합니다.")).to_be_visible()
    assert server.api("GET", "/api/config")["retention"]["maxTotalGb"] == 80


def test_F05_first_run_optional_features_stay_off_until_ticked(go, page, world, launch):
    server = _first_run(world, launch, page, recording=True)
    page.get_by_text("선택 기능 (모두 꺼짐)").click()
    page.get_by_label(re.compile("새 버전이 나오면 알려 주기")).check()
    expect(page.get_by_text("선택 기능 (1개 켜짐)")).to_be_visible()
    page.get_by_role("button", name=re.compile("시작하기")).click()
    page.wait_for_function("() => !document.body.innerText.includes('루미아 브리핑룸에 오신 것을')")
    cfg = server.api("GET", "/api/config")
    assert cfg["update"]["check"] is True
    assert cfg["telemetry"]["sendLabels"] is False
    assert cfg["telemetry"]["sendLogs"] is False


def test_F06_first_run_recording_folder_not_found_shows_the_help_expanded(go, page, world, launch, shot):
    _first_run(world, launch, page, recording=False)
    expect(page.get_by_text(re.compile("설정된 녹화 폴더를 찾을 수 없습니다"))).to_be_visible()
    expect(page.get_by_test_id("recording-root").get_by_text("배경 녹화")).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("이 폴더로 지정")).first).to_be_visible()
    expect(page.get_by_role("button", name=re.compile("시작하기"))).to_be_enabled()
    shot("first_run_folder_not_found")


def test_F07_first_run_says_so_when_automatic_cleanup_is_off(go, page, world, launch):
    _first_run(world, launch, page, recording=True, retention={"autoCleanEnabled": False, "maxTotalGb": 40.0})
    expect(page.get_by_text(re.compile("자동 정리가 꺼져 있어"))).to_be_visible()
    expect(page.get_by_text(re.compile("2~5GB"))).to_be_visible()


def test_F02_guide_tabs_all_open(go, page, shot):
    go("/")
    page.get_by_label("사용 안내").click()
    dialog = page.get_by_role("dialog")
    tabs = ["시작하기", "풀영상 화면", "클립", "자동 정리", "영상 파일", "폴더", "단축키"]
    for name in tabs:
        dialog.get_by_text(name, exact=True).first.click()
        page.wait_for_timeout(150)
        text = dialog.inner_text()
        assert "`" not in text and "{" not in text, f"{name} 탭에 마크업 글자가 남아 있다"
        shot(f"guide_{name}")
    page.keyboard.press("Escape")
    expect(page.get_by_role("dialog")).to_have_count(0)


def test_F03_guide_folder_picture_uses_the_real_folder_names(go, page):
    go("/")
    page.get_by_label("사용 안내").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_text("폴더", exact=True).first.click()
    text = dialog.inner_text()
    for name in ("clips", "full_video", "steam_replay", "vod", "보관함", "자동 보관"):
        assert name in text, f"폴더 그림에 {name} 이 없다"
