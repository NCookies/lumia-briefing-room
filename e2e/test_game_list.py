"""스팀 녹화 탭 게임 목록 — release-checklist 의 날짜 머리줄·접기·검색·`⋯` 메뉴·삭제 항목을 대신한다."""

import json
import re
import time

from playwright.sync_api import expect

from e2e.world import KEY_BR, KEY_BR2, KEY_COBALT, KEY_OLD


def game_search(page):
    return page.locator('input[aria-label="게임 검색"]:visible')


def row(page, key):
    return page.locator(f'[data-game="{key}"]')


def test_L01_date_headers_split_the_games_and_the_toolbar_order_is_fixed(go, page, shot):
    go("/")
    expect(page.get_by_text("9월 30일 (수)")).to_be_visible()
    expect(page.get_by_text("9월 28일 (월)")).to_be_visible()
    expect(page.get_by_text("게임 2개 · 클립 0개", exact=False).first).to_be_visible()
    expect(page.get_by_text("게임 4개", exact=True)).to_be_visible()
    for key in (KEY_BR, KEY_BR2, KEY_OLD, KEY_COBALT):
        expect(row(page, key)).to_have_count(1)
    toolbar = page.locator("body").inner_text()
    order = ["날짜 모두 펼치기", "날짜 모두 접기", "삭제 예정만 보기", "과거 녹화 분석", "게임 4개", "풀영상 1.0 MB"]
    positions = [toolbar.index(t) for t in order]
    assert positions == sorted(positions), f"도구 줄 순서가 다르다: {order}"
    assert "이 탭" not in toolbar, "자동 정리가 꺼져 있으면(이전 버전 설정을 그대로 쓰는 경우) 용량 막대는 숨긴다"
    expect(game_search(page)).to_be_visible()
    shot("list")


def test_L02_rows_show_placement_mode_and_kda(go, page):
    go("/")
    first = row(page, KEY_BR)
    expect(first).to_contain_text("#1")
    expect(first).to_contain_text("랭크")
    expect(first).to_contain_text("5 / 3 / 2")
    expect(first).to_contain_text("후보 3 · 보관 0")
    expect(row(page, KEY_COBALT)).to_contain_text("코발트")
    expect(row(page, KEY_COBALT)).to_contain_text("승리")


def test_L03_a_game_without_full_video_says_so(go, page, shot):
    go("/")
    expect(row(page, KEY_OLD)).to_contain_text("풀영상 없음")
    expect(row(page, KEY_BR)).not_to_contain_text("풀영상 없음")
    shot("no_full_video")


def test_L04_fold_a_day_and_it_stays_folded_after_reload(go, page, shot):
    go("/")
    page.get_by_text("9월 30일 (수)").click()
    expect(row(page, KEY_BR)).to_have_count(0)
    expect(row(page, KEY_OLD)).to_have_count(1)
    shot("folded")
    page.reload()
    page.wait_for_load_state("networkidle")
    expect(row(page, KEY_BR)).to_have_count(0)
    page.get_by_text("날짜 모두 펼치기").click()
    expect(row(page, KEY_BR)).to_have_count(1)
    page.get_by_text("날짜 모두 접기").click()
    expect(row(page, KEY_OLD)).to_have_count(0)


def test_L05_search_keeps_only_matching_games_and_says_where_it_matched(go, page, shot):
    go("/")
    search = game_search(page)
    search.fill("첫 교전")
    expect(row(page, KEY_BR)).to_have_count(1)
    expect(row(page, KEY_BR2)).to_have_count(0)
    expect(row(page, KEY_BR)).to_contain_text("후보")
    shot("search")
    search.fill("")
    expect(row(page, KEY_BR2)).to_have_count(1)


def test_L06_game_menu_items_and_disabled_state(go, page, shot):
    go("/")
    row(page, KEY_OLD).locator("button", has_text="⋯").click()
    menu = page.get_by_role("menu")
    for item in ("게임 정보 수정하기", "다시 분석", "풀영상만 삭제", "자동 보관 클립 삭제", "게임 전체 삭제"):
        expect(menu.get_by_role("menuitem", name=item)).to_be_visible()
    expect(menu.get_by_role("menuitem", name="풀영상만 삭제")).to_be_disabled()
    expect(menu.get_by_role("menuitem", name="게임 전체 삭제")).to_be_enabled()
    shot("menu")


def test_L07_deleting_a_whole_game_removes_the_row_and_it_does_not_come_back(go, page, server, shot):
    go("/")
    row(page, KEY_OLD).locator("button", has_text="⋯").click()
    page.get_by_role("menuitem", name="게임 전체 삭제").click()
    dialog = page.get_by_role("dialog")
    expect(dialog).to_be_visible()
    shot("confirm")
    dialog.get_by_role("button", name=re.compile("삭제")).last.click()
    expect(row(page, KEY_OLD)).to_have_count(0)
    server.restart()
    go("/")
    expect(row(page, KEY_OLD)).to_have_count(0)
    expect(row(page, KEY_BR)).to_have_count(1)


def test_L08_pin_button_explains_itself(go, page):
    go("/")
    pin = row(page, KEY_BR).get_by_role("button", name="고정")
    expect(pin).to_have_attribute("title", re.compile("자동 정리에서 제외"))


def test_L09_empty_steam_tab_shows_a_centered_message(world, launch, page, shot):
    server = launch()
    page.goto(server.url)
    notice = page.get_by_test_id("steam-empty")
    expect(notice).to_be_visible()
    expect(notice).to_contain_text("아직 처리한 게임이 없습니다")
    box = notice.bounding_box()
    viewport = page.viewport_size
    center_x = box["x"] + box["width"] / 2
    assert abs(center_x - viewport["width"] / 2) < viewport["width"] * 0.1, f"가운데에 있어야 한다: x={center_x}"
    assert box["y"] > 120, "도구 줄 아래여야 한다"
    shot("steam_empty")


def test_L10_usage_bar_shows_after_the_toolbar_buttons_when_auto_cleanup_is_on(world, launch, page, shot):
    world.seed_default_games()
    server = launch(extra_config={"retention": {"autoCleanEnabled": True, "maxTotalGb": 50, "budgetVersion": 2}})
    page.goto(server.url)
    expect(page.get_by_text(re.compile("이 탭 .* 전체"))).to_be_visible()
    toolbar = page.locator("body").inner_text()
    order = ["삭제 예정만 보기", "과거 녹화 분석", "게임 4개", "이 탭"]
    positions = [toolbar.index(t) for t in order]
    assert positions == sorted(positions), f"도구 줄 순서가 다르다: {order}"
    assert "/ 50 GB" in toolbar
    shot("usage_bar")


def test_L11_an_old_rumble_out_game_saved_as_normal_shows_as_rumble_out(world, launch, page):
    folder = world.add_game(KEY_BR, placement=4)
    game = json.loads((folder / "game.json").read_text(encoding="utf-8"))
    game["matchResult"].update(matchType="normal", matchLabel="름 아웃", total=5)
    (folder / "game.json").write_text(json.dumps(game, ensure_ascii=False), encoding="utf-8")
    server = launch()
    page.goto(server.url)
    expect(row(page, KEY_BR)).to_contain_text("럼블 아웃")
    expect(row(page, KEY_BR)).not_to_contain_text("일반")


def test_L12_due_badge_counts_the_auto_archived_clips_that_go_with_the_game(world, launch, page, shot):
    world.seed_default_games()
    server = launch(extra_config={"retention": {"autoCleanEnabled": True, "maxTotalGb": 0.0001, "budgetVersion": 2}})
    server.api("POST", f"/api/games/{KEY_BR}/candidates/{KEY_BR}_02/save", {"category": "자동 보관"})
    server.api("POST", f"/api/games/{KEY_BR}/candidates/{KEY_BR}_01/save", {})
    deadline = time.monotonic() + 10
    while server.api("GET", "/api/cleanup/preview").get(KEY_BR, {}).get("autoClips") != 1:
        assert time.monotonic() < deadline, "삭제 예정 미리보기가 클립 보관 뒤 다시 계산되어야 한다"
        time.sleep(0.3)
    assert len(list((world.root / "clips" / "보관함").glob("*.mp4"))) == 1
    assert len(list((world.root / "clips" / "자동 보관").glob("*.mp4"))) == 1
    page.goto(server.url)
    badge = row(page, KEY_BR).get_by_test_id("due-badge")
    expect(badge).to_contain_text("자동 보관 클립 1개 포함")
    page.get_by_role("button", name=re.compile("삭제 예정만 보기")).click()
    expect(row(page, KEY_BR)).to_have_count(1)
    expect(row(page, KEY_OLD)).to_have_count(0)
    shot("due_badge_auto_clips")


def test_L13_an_old_enabled_cleanup_asks_before_counting_auto_clips(world, launch, page, shot):
    world.seed_default_games()
    server = launch(extra_config={"retention": {"autoCleanEnabled": True, "maxTotalGb": 40}})
    page.goto(server.url)
    notice = page.get_by_test_id("cleanup-rule-notice")
    expect(notice).to_contain_text("40GB 한도에 자동 보관 클립")
    expect(notice).to_contain_text("적용하기 전까지는 전처럼 풀영상만 정리합니다")
    shot("rule_notice")
    notice.get_by_role("button", name="새 규칙 적용").click()
    page.get_by_role("dialog").get_by_role("button", name="새 규칙 적용").click()
    expect(notice).to_have_count(0)
    saved = json.loads(world.config_path.read_text(encoding="utf-8"))["retention"]
    assert saved["budgetVersion"] == 2 and saved["autoCleanEnabled"] is True and saved["maxTotalGb"] == 40
    page.reload()
    expect(page.get_by_text("게임 4개", exact=True)).to_be_visible()
    expect(page.get_by_test_id("cleanup-rule-notice")).to_have_count(0)


def test_L14_filter_chips_narrow_by_match_type_and_pinned_and_combine(go, page, shot):
    go("/")
    filters = page.get_by_role("group", name="게임 필터")
    expect(filters.get_by_role("button", name="일반")).to_be_disabled()
    expect(filters.get_by_role("button", name="럼블 아웃")).to_be_disabled()
    expect(filters.get_by_role("button", name="고정만")).to_be_disabled()
    filters.get_by_role("button", name="랭크").click()
    expect(row(page, KEY_COBALT)).to_have_count(0)
    for key in (KEY_BR, KEY_BR2, KEY_OLD):
        expect(row(page, key)).to_have_count(1)
    expect(page.get_by_text("게임 3 / 4개", exact=True)).to_be_visible()
    shot("game_filter")
    filters.get_by_role("button", name="코발트").click()
    expect(row(page, KEY_COBALT)).to_have_count(1)
    expect(page.get_by_text("게임 4 / 4개", exact=True)).to_be_visible()
    filters.get_by_role("button", name="랭크").click()
    expect(row(page, KEY_BR)).to_have_count(0)
    filters.get_by_role("button", name="코발트").click()
    expect(row(page, KEY_BR)).to_have_count(1)
    row(page, KEY_BR).get_by_role("button", name="고정").click()
    expect(filters.get_by_role("button", name="고정만")).to_be_enabled()
    filters.get_by_role("button", name="고정만").click()
    expect(row(page, KEY_BR)).to_have_count(1)
    expect(row(page, KEY_BR2)).to_have_count(0)
    filters.get_by_role("button", name="코발트").click()
    expect(page.get_by_text("필터에 맞는 게임이 없습니다.")).to_be_visible()
    filters.get_by_role("button", name="코발트").click()
    filters.get_by_role("button", name="고정만").click()
    expect(row(page, KEY_BR2)).to_have_count(1)
