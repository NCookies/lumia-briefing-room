"""클립 탭 `일괄 정리` — 자동 보관 비우기, 보관한 클립은 직접 고를 때만, 영상 없는 클립 정보는 보여 주고 고른 것만 지운다."""

import re

from playwright.sync_api import expect

from e2e.world import KEY_BR

PERMANENT = {"ui": {"deleteMode": "permanent"}}


def save_clip(server, cand_suffix: str, category: str) -> dict:
    return server.api("POST", f"/api/games/{KEY_BR}/candidates/{KEY_BR}_{cand_suffix}/save", {"category": category})


def category_counts(server) -> dict[str, int]:
    return {c["name"]: c["clipCount"] for c in server.api("GET", "/api/categories")["categories"]}


def open_cleanup(go, page):
    go("/#/clips")
    page.get_by_role("button", name="일괄 정리").locator("visible=true").click()
    dialog = page.get_by_test_id("clip-cleanup")
    expect(dialog).to_be_visible()
    return dialog


def test_C05_empty_auto_archive_keeps_archived_clips_and_survives_a_restart(go, page, world, launch, shot):
    world.seed_default_games()
    server = launch(extra_config=PERMANENT)
    save_clip(server, "01", "자동 보관")
    save_clip(server, "03", "보관함")

    dialog = open_cleanup(go, page)
    expect(dialog.get_by_test_id("cleanup-summary")).to_have_text(re.compile(r"^클립 1개 · .+ — 자동 보관 1개$"))
    expect(dialog.get_by_text("첫 교전")).to_be_visible()
    expect(dialog.get_by_text("마지막 교전")).to_have_count(0)
    shot("dialog")
    dialog.get_by_role("button", name="자동 보관 비우기").click()
    confirm = page.get_by_role("dialog").filter(has_text="정말 삭제하시겠습니까?")
    expect(confirm).to_contain_text("자동 보관을 비웁니다. 클립 1개")
    expect(confirm).to_contain_text("모두 자동 보관 클립입니다")
    confirm.get_by_role("button", name="삭제", exact=True).click()
    expect(dialog.get_by_test_id("cleanup-info")).to_have_text(re.compile(r"^클립 1개를 삭제했습니다"))
    expect(dialog.get_by_test_id("cleanup-summary")).to_have_text("조건에 맞는 클립이 없습니다")

    assert category_counts(server) == {"보관함": 1, "자동 보관": 0}
    server.restart()
    assert category_counts(server) == {"보관함": 1, "자동 보관": 0}


def test_C06_archived_clips_count_only_when_their_category_is_ticked(go, page, server):
    save_clip(server, "01", "자동 보관")
    save_clip(server, "03", "보관함")

    dialog = open_cleanup(go, page)
    expect(dialog.get_by_test_id("cleanup-summary")).to_contain_text("자동 보관 1개")
    dialog.get_by_role("checkbox", name="보관함").check()
    expect(dialog.get_by_test_id("cleanup-summary")).to_have_text(re.compile(r"^클립 2개 · .+ — 자동 보관 1개, 보관한 클립 1개$"))
    dialog.get_by_role("button", name="2개 삭제").click()
    confirm = page.get_by_role("dialog").filter(has_text="정말 삭제하시겠습니까?")
    expect(confirm).to_contain_text("직접 보관한 클립(보관함·내 카테고리) 1개가 들어 있습니다")
    confirm.get_by_role("button", name="취소").click()

    dialog.get_by_label("시작 날짜").fill("2030-01-01")
    expect(dialog.get_by_test_id("cleanup-summary")).to_have_text("조건에 맞는 클립이 없습니다")
    assert category_counts(server) == {"보관함": 1, "자동 보관": 1}


def test_C07_info_left_by_a_video_deleted_in_explorer_is_listed_and_deleted_only_when_chosen(go, page, world, launch, shot):
    world.seed_default_games()
    server = launch(extra_config=PERMANENT)
    save_clip(server, "03", "보관함")
    [video] = list((world.root / "clips" / "보관함").glob("*.mp4"))
    video.unlink()

    dialog = open_cleanup(go, page)
    dialog.get_by_role("tab", name=re.compile(r"영상 없는 정보 \(1\)")).click()
    expect(dialog.get_by_text("마지막 교전")).to_be_visible()
    assert len(server.api("GET", "/api/clip-cleanup/orphans")["orphans"]) == 1
    shot("orphans")
    dialog.get_by_role("checkbox", name="마지막 교전 선택").check()
    dialog.get_by_role("button", name="선택한 정보 삭제").click()
    confirm = page.get_by_role("dialog").filter(has_text="정말 삭제하시겠습니까?")
    expect(confirm).to_contain_text("영상이 없는 클립 정보 1개")
    confirm.get_by_role("button", name="삭제", exact=True).click()
    expect(dialog.get_by_test_id("cleanup-info")).to_have_text("클립 정보 1개를 삭제했습니다.")
    expect(dialog.get_by_text("영상 없이 남은 클립 정보가 없습니다.")).to_be_visible()
    assert server.api("GET", "/api/clip-cleanup/orphans")["orphans"] == []
