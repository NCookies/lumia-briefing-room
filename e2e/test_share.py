"""클립 공유 — 서버는 가짜 인코더·가짜 수신기(`run_server.py --fake-share`)를 쓰고, 서버로 간 요청은 로그로 확인한다."""

import json
import re
import time

import pytest
from playwright.sync_api import expect

from e2e.test_clipboard_copy import open_first_clip
from e2e.test_clips_tab import save_clip
from e2e.world import KEY_BR


@pytest.fixture
def server(world, launch, request):
    world.seed_default_games()
    return launch(share=getattr(request, "param", "on"))


def share_button(page):
    return page.get_by_role("button", name="공유", exact=True)


def wait_job(server, clip_id):
    job_id = server.api("POST", f"/api/share/clips/{clip_id}", {"lifetimeDays": 30})["jobId"]
    for _ in range(100):
        job = server.api("GET", f"/api/share/jobs/{job_id}")
        if job["state"] != "running":
            return job
        time.sleep(0.1)
    raise AssertionError("공유 작업이 끝나지 않았다")


def test_S01_sharing_a_kept_clip_shows_what_is_uploaded_and_gives_a_link(go, page, server, shot):
    save_clip(server)
    open_first_clip(go, page)
    expect(share_button(page)).to_be_visible()
    share_button(page).click()
    dialog = page.get_by_role("dialog", name="클립 공유")
    expect(dialog).to_contain_text("영상 속 다른 플레이어의 닉네임")
    expect(dialog).to_contain_text("링크를 아는 누구나 볼 수 있습니다")
    expect(dialog).to_contain_text("클립 제목·메모·게임 정보·닉네임 설정·파일 경로")
    shot("share_dialog")
    dialog.get_by_label("90일").check()
    dialog.get_by_role("button", name="올리기").click()
    expect(dialog.get_by_text(re.compile(r"공유용 영상 만드는 중… \d+%"))).to_be_visible()
    expect(dialog.get_by_label("공유 링크")).to_have_value(re.compile(r"https://lumia\.test/c/\w+"))
    expect(dialog).to_contain_text("디스코드에 붙여 넣으면 바로 재생됩니다")
    shot("share_done")
    created = [r for r in server.share_requests() if r["method"] == "POST" and r["url"].endswith("/v1/shares")]
    assert len(created) == 1 and created[0]["body"]["lifetimeDays"] == 90
    assert "첫 교전" not in json.dumps(server.share_requests(), ensure_ascii=False)
    dialog.get_by_role("button", name="닫기").click()
    page.reload()
    expect(page.get_by_role("button", name="링크 복사")).to_be_visible()
    expect(share_button(page)).to_have_count(0)


@pytest.mark.parametrize("server", ["disabled", None], indirect=True, ids=["server-off", "switch-off"])
def test_S02_no_share_button_when_the_server_or_the_switch_is_off(go, page, server):
    save_clip(server)
    open_first_clip(go, page)
    expect(page.get_by_role("button", name="클립보드로 복사")).to_be_visible()
    page.wait_for_timeout(500)
    expect(share_button(page)).to_have_count(0)
    expect(page.get_by_role("button", name="링크 복사")).to_have_count(0)


def test_S03_a_vod_clip_has_no_share_button(world, launch, page):
    world.seed_default_games()
    vid = world.add_vod("방송A", games=1, tail=10)
    server = launch(share="on")
    key = f"vod_{vid}_g01"
    server.api("POST", f"/api/games/{key}/candidates/{key}_0011/save", {})
    page.goto(server.url + "/#/clips")
    page.wait_for_load_state("networkidle")
    page.get_by_text("보관함", exact=True).first.click()
    page.get_by_test_id("clip-open").locator("visible=true").first.click()
    expect(page).to_have_url(re.compile(r"#/clips/.+/clip/"))
    expect(page.get_by_role("button", name="클립보드로 복사")).to_be_visible()
    page.wait_for_timeout(500)
    expect(share_button(page)).to_have_count(0)


def test_S04_my_links_list_shows_the_link_and_delete_removes_it(go, page, server, shot):
    clip_id = save_clip(server)["clipId"]
    job = wait_job(server, clip_id)
    assert job["state"] == "done", job["message"]
    share_id = job["link"]["shareId"]
    go("/#/steam")
    page.get_by_role("button", name=re.compile("옵션")).click()
    page.get_by_role("button", name="정보·진단", exact=True).click()
    page.get_by_role("button", name="내가 공유한 링크 보기").click()
    row = page.locator(f'[data-share="{share_id}"]')
    expect(row).to_contain_text(f"https://lumia.test/c/{share_id}")
    expect(row).to_contain_text("일 남음")
    shot("share_links")
    row.get_by_role("button", name="삭제").click()
    page.get_by_role("dialog").filter(has_text="이 링크를 지울까요").get_by_role("button", name="삭제").click()
    expect(row).to_have_count(0)
    assert any(r["method"] == "DELETE" for r in server.share_requests())
