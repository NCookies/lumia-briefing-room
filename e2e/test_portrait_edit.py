"""초상화 고치기 — 풀영상 장면에서 다시 고르기·"이 캐릭터 아님"으로 비우기, 잠금이 재시작·클립 탭까지 가는지."""

import json
import re
import subprocess

from playwright.sync_api import expect

from e2e.world import KEY_BR, KEY_COBALT, KEY_OLD

SLOTS = ("me", "teammate1", "teammate2")


def row(page, key):
    return page.locator(f'[data-game="{key}"]')


def seed_portraits(world, key):
    folder = world.steam_games / key
    for slot in SLOTS:
        subprocess.run([world.ffmpeg, "-y", "-loglevel", "error", "-ss", "1", "-i", str(world.sample_video),
                        "-frames:v", "1", "-vf", "scale=157:77", str(folder / f"portrait_{slot}.jpg")], check=True)
    game = json.loads((folder / "game.json").read_text(encoding="utf-8"))
    game.update(portraits={slot: f"portrait_{slot}.jpg" for slot in SLOTS}, portraitsSource="route_select")
    (folder / "game.json").write_text(json.dumps(game, ensure_ascii=False), encoding="utf-8")


def open_dialog(page, key):
    row(page, key).locator("button", has_text="⋯").click()
    page.get_by_role("menuitem", name="초상화 고치기").click()
    dialog = page.get_by_role("dialog", name="초상화 고치기")
    expect(dialog).to_be_visible()
    return dialog


def test_L15_a_wrong_portrait_is_recut_from_a_full_video_frame_or_cleared_and_stays_fixed(world, launch, page, shot):
    world.seed_default_games()
    seed_portraits(world, KEY_BR)
    server = launch()
    clip_id = server.api("POST", f"/api/games/{KEY_BR}/candidates/{KEY_BR}_01/save", {})["clipId"]
    page.goto(server.url)
    expect(row(page, KEY_BR).locator("[data-portrait] img")).to_have_count(3)

    dialog = open_dialog(page, KEY_BR)
    frames = dialog.get_by_test_id("portrait-frames").locator("li")
    expect(frames.first).to_be_visible(timeout=30000)
    expect(dialog).to_contain_text("선택 화면을 알아보지 못해")
    dialog.locator('[data-slot="teammate2"]').get_by_role("button", name="이 캐릭터 아님").click()
    expect(dialog.locator('[data-slot="teammate2"]')).to_contain_text("비어 있음")
    frames.nth(1).get_by_role("button").first.click()
    expect(dialog.locator('[data-slot="me"] img')).to_have_attribute("src", re.compile(r"portrait-frames/me\?t="))
    shot("dialog")
    dialog.get_by_role("button", name="저장").click()
    expect(dialog).to_have_count(0)

    portraits = row(page, KEY_BR).locator("[data-portrait]")
    expect(portraits).to_have_count(3)
    expect(row(page, KEY_BR).locator('[data-portrait="teammate2"] img')).to_have_count(0)
    expect(row(page, KEY_BR).locator('[data-portrait="me"] img')).to_have_attribute("src", re.compile(r"portrait_me_edit\.jpg\?v="))
    shot("row")

    server.restart()
    page.goto(server.url)
    expect(row(page, KEY_BR).locator('[data-portrait="teammate2"] img')).to_have_count(0)
    expect(row(page, KEY_BR).locator('[data-portrait="me"] img')).to_have_count(1)
    game = server.api("GET", f"/api/games/{KEY_BR}")
    assert game["portraitsSource"] == "manual" and game["portraits"]["teammate2"] is None

    clip = server.api("GET", f"/api/clips/{clip_id}")
    assert clip["teammatePortraitPaths"][1] is None and clip["portraitsEditedAt"] == game["portraitsEditedAt"]
    page.goto(server.url + "/#/clips")
    page.get_by_text("보관함", exact=True).first.click()
    card_portraits = page.get_by_test_id("clip-open").locator("visible=true").first.locator("..").locator('img[alt="팀원"], img[alt="내 캐릭터"]')
    expect(card_portraits).to_have_count(2)
    shot("clip_card")


def test_L16_without_a_full_video_a_portrait_can_only_be_cleared_and_cobalt_has_no_portrait_menu(world, go, page, server, shot):
    seed_portraits(world, KEY_OLD)
    go("/")
    dialog = open_dialog(page, KEY_OLD)
    expect(dialog).to_contain_text("풀영상이 없어 다른 장면에서 다시 고를 수 없습니다")
    save = dialog.get_by_role("button", name="저장")
    expect(save).to_be_disabled()
    dialog.locator('[data-slot="me"]').get_by_role("button", name="이 캐릭터 아님").click()
    shot("no_full_video")
    save.click()
    expect(row(page, KEY_OLD).locator('[data-portrait="me"] img')).to_have_count(0)
    expect(row(page, KEY_OLD).locator('[data-portrait="teammate1"] img')).to_have_count(1)

    row(page, KEY_COBALT).locator("button", has_text="⋯").click()
    menu = page.get_by_role("menu")
    expect(menu.get_by_role("menuitem", name="게임 정보 수정하기")).to_be_visible()
    expect(menu.get_by_role("menuitem", name="초상화 고치기")).to_have_count(0)
