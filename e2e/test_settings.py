"""옵션 화면 — 알림 설정."""

import re

from playwright.sync_api import expect


def test_N01_analysis_notice_option_is_on_by_default_and_saves_when_turned_off(go, page, world, launch):
    world.seed_default_games()
    server = launch()
    go("#/steam")
    page.get_by_role("button", name=re.compile("옵션")).click()
    box = page.get_by_label("경기 분석이 끝나면 Windows 알림으로 알려 주기")
    expect(box).to_be_checked()
    box.uncheck()
    expect(box).not_to_be_checked()
    for _ in range(20):
        if server.api("GET", "/api/config")["ui"]["notifyAnalysisDone"] is False:
            break
        page.wait_for_timeout(100)
    assert server.api("GET", "/api/config")["ui"]["notifyAnalysisDone"] is False
