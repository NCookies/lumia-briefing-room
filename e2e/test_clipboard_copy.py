"""클립 영상 파일을 클립보드로 복사 — 서버는 실제 클립보드 대신 가짜(`--fake-clipboard`)를 쓴다."""

import re
from pathlib import Path

from playwright.sync_api import expect

from e2e.test_clips_tab import save_clip


def open_first_clip(go, page):
    go("/#/clips")
    page.get_by_text("보관함", exact=True).first.click()
    page.get_by_test_id("clip-open").locator("visible=true").first.click()
    expect(page).to_have_url(re.compile(r"#/clips/.+/clip/"))


def test_K01_viewer_copy_button_puts_the_clip_file_on_the_clipboard_and_shows_size(go, page, server, shot):
    save_clip(server)
    open_first_clip(go, page)
    page.get_by_role("button", name="클립보드로 복사").click()
    notice = page.get_by_role("status").filter(has_text="클립보드에 복사했습니다")
    expect(notice).to_contain_text("Ctrl+V 로 붙여넣으세요")
    expect(notice).to_contain_text(re.compile(r"\((\d+(\.\d+)? (KB|MB|GB))\)"))
    copied = server.copied_files()
    assert len(copied) == 1 and Path(copied[0]).suffix == ".mp4" and Path(copied[0]).is_file()
    shot("clip_copied")


def test_K02_select_mode_copies_every_selected_clip(go, page, server):
    save_clip(server, "01")
    save_clip(server, "03")
    go("/#/clips")
    page.get_by_text("보관함", exact=True).first.click()
    page.get_by_role("button", name="선택", exact=True).click()
    copy = page.get_by_role("button", name="클립보드로 복사")
    expect(copy).to_be_disabled()
    page.get_by_role("button", name="모두 선택").click()
    copy.click()
    expect(page.get_by_text(re.compile(r"클립 2개를 클립보드에 복사했습니다"))).to_be_visible()
    assert len(server.copied_files()) == 2


def test_K03_a_missing_clip_file_shows_an_error_and_copies_nothing(go, page, world, server):
    save_clip(server)
    open_first_clip(go, page)
    for video in world.root.rglob("*.mp4"):
        if "clips" in video.parts:
            video.unlink()
    page.get_by_role("button", name="클립보드로 복사").click()
    expect(page.get_by_text("영상 파일을 찾을 수 없습니다")).to_be_visible()
    assert server.copied_files() == []
