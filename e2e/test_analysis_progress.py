"""분석 진행 표시 — 빈 목록의 큰 판과 헤더 아래 얇은 띠가 실제 진행률을 보인다."""

import re

from playwright.sync_api import expect

RUNNING = {
    "state": "running",
    "phase": "process",
    "fraction": 0.42,
    "sessionIndex": 2,
    "sessionTotal": 5,
    "gamesDone": 0,
    "gamesTotal": 3,
    "clips": 4,
    "error": None,
    "result": None,
}


def _fake_backfill(page, status):
    page.route(re.compile(r".*/api/backfill$"), lambda route: route.fulfill(json=status))


def test_A01_empty_list_while_backfill_runs_shows_the_panel_with_the_real_percent(world, launch, page, shot):
    _fake_backfill(page, RUNNING)
    server = launch()
    page.goto(server.url)
    panel = page.get_by_test_id("steam-analyzing")
    expect(panel).to_be_visible()
    expect(panel.locator(".pct")).to_have_text("42%")
    expect(panel).to_contain_text("2/5 클립 만드는 중")
    expect(panel).to_contain_text("끝나면 목록이 자동으로 갱신됩니다")
    expect(page.get_by_test_id("steam-empty")).to_have_count(0)
    shot("steam_analyzing")


def test_A02_the_strip_under_the_header_shows_the_percent_on_one_line(world, launch, page, shot):
    _fake_backfill(page, RUNNING)
    server = launch()
    page.goto(server.url)
    strip = page.get_by_test_id("activity-bar")
    expect(strip).to_be_visible()
    expect(strip.get_by_test_id("activity-item")).to_contain_text("PAST_RECORDINGS")
    expect(strip.get_by_test_id("activity-item")).to_contain_text("과거 녹화 분석 중")
    expect(strip.get_by_test_id("activity-item")).to_contain_text("42%")
    assert strip.bounding_box()["height"] <= 36
    expect(page.get_by_role("button", name="과거 녹화 분석 중 42%")).to_be_visible()
    shot("activity_strip")


def test_A03_with_nothing_running_the_plain_empty_state_stays(world, launch, page):
    server = launch()
    page.goto(server.url)
    expect(page.get_by_test_id("steam-empty")).to_be_visible()
    expect(page.get_by_test_id("steam-analyzing")).to_have_count(0)
    expect(page.get_by_test_id("activity-bar")).to_have_count(0)
