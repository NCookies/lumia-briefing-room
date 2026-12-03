"""시작 화면 — 창을 새로 열면 한 번 끝까지, 클릭으로 넘김, 시작 요청 실패, 시작 화면 코드가 망가져도 앱은 열림.

다른 시나리오는 동작 줄이기로 열어 시작 화면이 바로 닫히고(conftest), 여기서만 애니메이션을 켠다.
"""

import re
import time

from playwright.sync_api import expect


def _animate(page):
    page.emulate_media(reduced_motion="no-preference")


def test_B01_boot_plays_once_to_the_end_with_real_values_then_the_app_is_usable(page, server, shot):
    _animate(page)
    start = time.monotonic()
    page.goto(server.url)
    boot = page.locator("#boot")
    expect(boot.locator('[data-step="BRIEFING_ROOM"]')).to_be_visible()
    expect(boot.locator('[data-step="READY"]')).to_be_visible(timeout=8000)
    expect(boot.locator('[data-step="GAME_INDEX"] .st')).to_have_text("4")
    shot("ready")
    expect(boot).to_have_count(0, timeout=8000)
    assert time.monotonic() - start > 4.0
    page.get_by_role("tab", name="영상 파일").click()
    expect(page.get_by_role("tab", name="영상 파일")).to_have_attribute("aria-selected", "true")


def test_B02_click_skips_the_boot_and_a_reload_does_not_replay_it(page, server):
    _animate(page)
    page.goto(server.url)
    boot = page.locator("#boot")
    expect(boot.locator('[data-step="BRIEFING_ROOM"]')).to_be_visible()
    boot.click(position={"x": 200, "y": 200})
    expect(boot).to_have_count(0, timeout=1000)
    expect(page.locator("[data-game]").first).to_be_visible()

    start = time.monotonic()
    page.reload()
    expect(page.locator("#boot")).to_have_count(0, timeout=3000)
    assert time.monotonic() - start < 3.0


def test_B03_startup_failure_shows_the_error_with_retry_and_open_anyway(page, server, shot):
    _animate(page)
    page.route(re.compile(r".*/api/games\?source=steam.*"), lambda route: route.fulfill(status=500, body="x"))
    page.goto(server.url)
    boot = page.locator("#boot")
    failed = boot.locator('[data-step="GAME_INDEX"]')
    expect(failed).to_have_class(re.compile(r"\bfail\b"), timeout=10000)
    expect(boot.get_by_role("alert")).to_have_text("게임 목록 불러오기에 실패했습니다 (500)")
    expect(boot.get_by_role("button", name="다시 시도")).to_be_visible()
    shot("fail")

    page.unroute(re.compile(r".*/api/games\?source=steam.*"))
    boot.get_by_role("button", name="다시 시도").click()
    expect(page.locator('#boot [data-step="READY"]')).to_be_visible(timeout=10000)
    page.locator("#boot").click(position={"x": 200, "y": 200})
    expect(page.locator("#boot")).to_have_count(0, timeout=1000)
    expect(page.locator("[data-game]").first).to_be_visible()


def test_B04_open_anyway_closes_the_failed_boot_and_shows_the_app(page, server):
    page.route(re.compile(r".*/api/games\?source=steam.*"), lambda route: route.fulfill(status=500, body="x"))
    page.goto(server.url)
    expect(page.locator("#boot").get_by_role("alert")).to_be_visible(timeout=10000)
    page.locator("#boot").get_by_role("button", name="그대로 열기").click()
    expect(page.locator("#boot")).to_have_count(0, timeout=1000)
    expect(page.get_by_text("게임 목록 불러오기에 실패했습니다 (500)")).to_be_visible()


def test_B05_a_broken_boot_screen_never_blocks_the_app(page, server):
    page.add_init_script("""
        new MutationObserver((_, obs) => {
          const bars = document.querySelector('#boot .bars')
          if (bars) { bars.remove(); obs.disconnect() }
        }).observe(document, { childList: true, subtree: true })
    """)
    _animate(page)
    page.goto(server.url)
    expect(page.locator("#boot")).to_have_count(0, timeout=3000)
    expect(page.locator("[data-game]").first).to_be_visible()
