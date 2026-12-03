import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from lumia_briefing_room.config import AUTO_ARCHIVE_FOLDER, ARCHIVE_FOLDER, Config, PathsConfig, RetentionConfig, resolve_paths
from lumia_briefing_room.pipeline import storage_budget
from lumia_briefing_room.pipeline.auto_clips import find_auto_clips

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
UNIT = 1000


def make_cfg(tmp_path, **retention):
    return Config(
        paths=PathsConfig(root=tmp_path / "store", temp=tmp_path / "tmp"),
        retention=RetentionConfig(**{"auto_clean_enabled": True, "max_total_gb": None, **retention}),
    )


def gb(units: float) -> float:
    return units * UNIT / 1024**3


def make_game(cfg, days_ago, *, full=UNIT * 4, clips=(), pinned=False, certain=()):
    """clips: [(clip_id, category, size)]. 후보마다 클립 하나."""
    resolved = resolve_paths(cfg.paths)
    start = NOW - timedelta(days=days_ago)
    key = f"{start:%Y%m%d_%H%M%S}"
    folder = resolved.games_steam / key
    folder.mkdir(parents=True)
    if full:
        (folder / "full.mp4").write_bytes(b"f" * full)
    candidates = []
    for i, (clip_id, category, size) in enumerate(clips):
        make_clip(cfg, clip_id, category, size, match_start=start)
        candidates.append(
            {"id": f"{key}_{i:02d}", "tags": ["kill"] if clip_id in certain else [], "certain": clip_id in certain,
             "start": 0, "end": 5, "user": {"savedClipId": clip_id, "savedStart": 0, "savedEnd": 5}}
        )
    data = {
        "gameKey": key, "matchStartUtc": start.isoformat().replace("+00:00", "Z"),
        "fullVideo": {"path": "full.mp4", "sizeBytes": full} if full else None,
        "candidates": candidates, "pinned": pinned,
    }
    (folder / "game.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def make_clip(cfg, clip_id, category, size, *, match_start=None, meta=True):
    resolved = resolve_paths(cfg.paths)
    video = resolved.clips_root / category / f"{clip_id}.mp4"
    video.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"c" * size)
    if meta:
        resolved.library_steam.mkdir(parents=True, exist_ok=True)
        info = {"title": clip_id, "tags": []}
        if match_start is not None:
            info["matchStartUtc"] = match_start.isoformat().replace("+00:00", "Z")
        (resolved.library_steam / f"{clip_id}.json").write_text(json.dumps(info), encoding="utf-8")
    return video


def plan(cfg):
    return storage_budget.plan(cfg, now=NOW)


def clip_ids(p):
    return sorted(c.clip_id or c.video.name for c in p.clips_to_delete)


def test_auto_clips_count_toward_the_cap_and_go_after_their_game_full_video(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(5))
    old = make_game(cfg, 10, clips=[("old_a", AUTO_ARCHIVE_FOLDER, UNIT), ("old_b", AUTO_ARCHIVE_FOLDER, UNIT)])
    new = make_game(cfg, 1, clips=[("new_a", AUTO_ARCHIVE_FOLDER, UNIT)])

    p = plan(cfg)

    assert p.to_delete == [old]
    assert clip_ids(p) == ["old_a", "old_b"]
    assert p.bytes_to_free == 6 * UNIT
    assert new not in p.to_delete


def test_full_video_of_an_old_game_goes_before_clips_of_the_same_game(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(6))
    old = make_game(cfg, 10, clips=[("old_a", AUTO_ARCHIVE_FOLDER, UNIT)])
    make_game(cfg, 1, clips=[("new_a", AUTO_ARCHIVE_FOLDER, UNIT)])

    p = plan(cfg)

    assert p.to_delete == [old] and p.clips_to_delete == []


def test_clips_archived_by_the_user_are_neither_counted_nor_deleted(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(5))
    make_game(cfg, 10, clips=[("kept", ARCHIVE_FOLDER, UNIT * 50), ("mine", "내 카테고리", UNIT * 50)])

    p = plan(cfg)

    assert p.to_delete == [] and p.clips_to_delete == []
    assert storage_budget.usage(cfg)["totalBytes"] == 4 * UNIT


def test_pinned_game_keeps_its_auto_clips_but_they_still_count(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(5))
    make_game(cfg, 10, pinned=True, clips=[("pinned_a", AUTO_ARCHIVE_FOLDER, UNIT)])
    newer = make_game(cfg, 5, full=UNIT, clips=[("newer_a", AUTO_ARCHIVE_FOLDER, UNIT)])

    p = plan(cfg)

    assert p.to_delete == [newer] and clip_ids(p) == ["newer_a"]


def test_preserve_before_delete_protects_certain_clips(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(0.5), preserve_before_delete=True)
    make_game(cfg, 10, full=0, clips=[("kill", AUTO_ARCHIVE_FOLDER, UNIT), ("weak", AUTO_ARCHIVE_FOLDER, UNIT)], certain=("kill",))

    assert clip_ids(plan(cfg)) == ["weak"]
    cfg.retention.preserve_before_delete = False
    assert clip_ids(plan(cfg)) == ["kill", "weak"]


def test_old_rule_counts_only_full_videos(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(5), budget_version=1)
    make_game(cfg, 10, clips=[("a", AUTO_ARCHIVE_FOLDER, UNIT * 10)])

    p = plan(cfg)

    assert p.to_delete == [] and p.clips_to_delete == []
    assert storage_budget.usage(cfg)["totalBytes"] == 4 * UNIT


def test_age_and_count_limits_stay_full_video_only(tmp_path):
    cfg = make_cfg(tmp_path, max_age_days=5, max_count=1)
    old = make_game(cfg, 10, clips=[("old_a", AUTO_ARCHIVE_FOLDER, UNIT)])

    p = plan(cfg)

    assert p.to_delete == [old] and p.clips_to_delete == []


def test_video_without_clip_info_in_auto_archive_is_counted_and_deleted_by_file_time(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(4))
    make_game(cfg, 1)
    orphan = make_clip(cfg, "lost", AUTO_ARCHIVE_FOLDER, UNIT, meta=False)
    stamp = (NOW - timedelta(days=30)).timestamp()
    os.utime(orphan, (stamp, stamp))

    p = plan(cfg)

    assert [c.video for c in p.clips_to_delete] == [orphan] and p.to_delete == []


def test_legacy_layout_has_no_auto_clips(tmp_path):
    cfg = Config(paths=PathsConfig(clips=tmp_path / "clips", games=tmp_path / "games"))
    (tmp_path / "clips" / AUTO_ARCHIVE_FOLDER).mkdir(parents=True)
    (tmp_path / "clips" / AUTO_ARCHIVE_FOLDER / "x.mp4").write_bytes(b"x")
    assert find_auto_clips(cfg) == []


def test_run_deletes_auto_clips_and_unmarks_their_candidates(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(4))
    old = make_game(cfg, 10, clips=[("old_a", AUTO_ARCHIVE_FOLDER, UNIT), ("kept", ARCHIVE_FOLDER, UNIT)])
    make_game(cfg, 1)
    resolved = resolve_paths(cfg.paths)

    result = storage_budget.run(cfg, now=NOW)

    assert result.to_delete == [old] and clip_ids(result) == ["old_a"]
    assert not (resolved.clips_root / AUTO_ARCHIVE_FOLDER / "old_a.mp4").exists()
    assert not (resolved.library_steam / "old_a.json").exists()
    assert (resolved.clips_root / ARCHIVE_FOLDER / "kept.mp4").exists()
    cands = json.loads((old / "game.json").read_text(encoding="utf-8"))["candidates"]
    assert "savedClipId" not in cands[0]["user"] and not cands[0]["user"].get("dismissed")
    assert cands[1]["user"]["savedClipId"] == "kept"


def test_preview_lists_auto_clips_per_game(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=gb(4))
    old = make_game(cfg, 10, clips=[("old_a", AUTO_ARCHIVE_FOLDER, UNIT), ("old_b", AUTO_ARCHIVE_FOLDER, UNIT)])
    clips_only = make_game(cfg, 8, full=0, clips=[("mid_a", AUTO_ARCHIVE_FOLDER, UNIT)])
    make_game(cfg, 1)

    preview = storage_budget.preview(cfg)

    assert preview[old.name]["fullVideo"] is True and preview[old.name]["autoClips"] == 2
    assert preview[clips_only.name] == {"reason": "size", "dueAt": None, "preserveCount": 0, "fullVideo": False, "autoClips": 1}


def test_usage_splits_full_videos_and_auto_clips(tmp_path):
    cfg = make_cfg(tmp_path, max_total_gb=50)
    make_game(cfg, 1, clips=[("a", AUTO_ARCHIVE_FOLDER, UNIT), ("b", ARCHIVE_FOLDER, UNIT)])

    usage = storage_budget.usage(cfg)

    assert usage["fullVideoBytes"] == 4 * UNIT and usage["steamBytes"] == 4 * UNIT and usage["vodBytes"] == 0
    assert usage["autoClipBytes"] == UNIT and usage["autoClipCount"] == 1
    assert usage["totalBytes"] == 5 * UNIT and usage["limitGb"] == 50 and usage["budgetVersion"] == 2


@pytest.fixture
def client(tmp_path):
    from fastapi.testclient import TestClient

    from lumia_briefing_room.api.app import create_app
    from lumia_briefing_room.config import save_config

    cfg = make_cfg(tmp_path, max_total_gb=gb(4))
    path = tmp_path / "config.json"
    save_config(cfg, path)
    return TestClient(create_app(cfg, config_path=path)), cfg


def test_api_dry_run_and_usage_count_auto_clips(client):
    c, cfg = client
    make_game(cfg, 10, full=UNIT, clips=[("a", AUTO_ARCHIVE_FOLDER, UNIT)])
    make_game(cfg, 1, full=UNIT * 4)

    body = c.post("/api/cleanup", json={"dryRun": True}).json()
    assert body["toDelete"] == 1 and body["autoClips"] == 1 and body["bytesToFree"] == 2 * UNIT
    usage = c.get("/api/cleanup/usage").json()
    assert usage["totalBytes"] == 6 * UNIT and usage["autoClipBytes"] == UNIT


def test_api_dry_run_can_preview_unsaved_settings(client):
    c, cfg = client
    make_game(cfg, 10, full=UNIT, clips=[("a", AUTO_ARCHIVE_FOLDER, UNIT)])

    body = c.post("/api/cleanup", json={"dryRun": True, "retention": {"maxTotalGb": gb(1)}}).json()
    assert body["toDelete"] == 1 and body["autoClips"] == 0
    assert c.get("/api/config").json()["retention"]["maxTotalGb"] == gb(4)


def upgraded_client(tmp_path, retention):
    """이전 버전이 쓴 설정 파일(budgetVersion 없음)로 앱을 켠다."""
    from fastapi.testclient import TestClient

    from lumia_briefing_room.api.app import create_app
    from lumia_briefing_room.config import load_config

    path = tmp_path / "config.json"
    path.write_text(json.dumps({"paths": {"root": str(tmp_path / "store"), "temp": str(tmp_path / "tmp")}, "retention": retention}), encoding="utf-8")
    cfg = load_config(path)
    return TestClient(create_app(cfg, config_path=path)), cfg, path


def test_upgrade_with_cleanup_on_keeps_the_old_rule_until_the_user_confirms(tmp_path):
    c, cfg, path = upgraded_client(tmp_path, {"autoCleanEnabled": True, "maxTotalGb": gb(5)})
    old = make_game(cfg, 10, full=UNIT, clips=[("a", AUTO_ARCHIVE_FOLDER, UNIT * 3), ("b", AUTO_ARCHIVE_FOLDER, UNIT * 3)])
    make_game(cfg, 1, full=UNIT)
    auto = resolve_paths(cfg.paths).clips_root / AUTO_ARCHIVE_FOLDER

    rule = c.get("/api/cleanup/rule").json()
    assert rule["pending"] is True and rule["budgetVersion"] == 1
    assert rule["preview"]["toDelete"] == 1 and rule["preview"]["autoClips"] == 1
    assert rule["usage"]["autoClipBytes"] == 6 * UNIT

    ran = c.post("/api/cleanup", json={"dryRun": False}).json()
    assert ran["toDelete"] == 0 and ran["autoClips"] == 0
    assert sorted(p.name for p in auto.iterdir()) == ["a.mp4", "b.mp4"]
    assert c.get("/api/cleanup/preview").json() == {}

    accepted = c.post("/api/cleanup/rule", json={}).json()
    assert accepted["pending"] is False
    assert json.loads(path.read_text(encoding="utf-8"))["retention"]["budgetVersion"] == 2
    ran = c.post("/api/cleanup", json={"dryRun": False}).json()
    assert ran["toDelete"] == 1 and ran["autoClips"] == 1
    assert not (old / "full.mp4").exists()


def test_confirming_the_new_rule_can_raise_the_cap_at_the_same_time(tmp_path):
    c, cfg, path = upgraded_client(tmp_path, {"autoCleanEnabled": True, "maxTotalGb": 40})
    c.post("/api/cleanup/rule", json={"maxTotalGb": 120})
    saved = json.loads(path.read_text(encoding="utf-8"))["retention"]
    assert saved["budgetVersion"] == 2 and saved["maxTotalGb"] == 120


def test_upgrade_with_cleanup_off_stays_off_and_needs_no_confirmation(tmp_path):
    c, cfg, _ = upgraded_client(tmp_path, {"autoCleanEnabled": False, "maxTotalGb": 40})
    make_game(cfg, 10, clips=[("a", AUTO_ARCHIVE_FOLDER, UNIT)])
    assert c.get("/api/cleanup/rule").json()["pending"] is False
    assert c.post("/api/cleanup", json={"dryRun": False}).json()["applied"] is False
    assert (resolve_paths(cfg.paths).clips_root / AUTO_ARCHIVE_FOLDER / "a.mp4").exists()


def test_turning_cleanup_on_switches_to_the_new_rule(tmp_path):
    c, cfg, path = upgraded_client(tmp_path, {"autoCleanEnabled": True, "maxTotalGb": 40})
    c.put("/api/config", json={"retention": {"autoCleanEnabled": False}})
    assert json.loads(path.read_text(encoding="utf-8"))["retention"]["budgetVersion"] == 1
    c.put("/api/config", json={"retention": {"autoCleanEnabled": True}})
    assert json.loads(path.read_text(encoding="utf-8"))["retention"]["budgetVersion"] == 2
    assert c.get("/api/cleanup/rule").json()["pending"] is False
