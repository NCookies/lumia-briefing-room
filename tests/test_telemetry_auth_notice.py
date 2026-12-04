import httpx
import pytest

from lumia_briefing_room.pipeline.notices import NoticeCenter
from lumia_briefing_room.telemetry.sender import AUTH_REJECTED, DAY
from lumia_briefing_room.telemetry.state import TelemetryState
from test_telemetry_sender import Env


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


@pytest.fixture
def center():
    sent: list[tuple[str, str]] = []
    c = NoticeCenter(notifier=lambda title, message: sent.append((title, message)))
    c.sent = sent
    return c


def kinds(center):
    return [n["kind"] for n in center.list()]


def test_401_on_labels_posts_the_update_notice_once(env, center):
    env.add_clip("c1")
    env.respond(401)
    sender = env.sender(notices=center)
    sender.run_once()
    assert kinds(center) == [AUTH_REJECTED]
    assert "서버 연결 정보가 바뀌었습니다. 업데이트해 주세요" in center.list()[0]["message"]
    assert len(center.sent) == 1

    center.clear(AUTH_REJECTED)
    env.clock.advance(DAY)
    sender.run_once()
    assert len(center.sent) == 1 and center.list() == []


def test_a_later_successful_send_clears_the_notice_and_the_state(env, center):
    env.add_clip("c1")
    env.respond(401)
    sender = env.sender(notices=center)
    sender.run_once()
    assert sender.status()["authRejectedAt"] == env.clock.now

    env.respond(200)
    env.clock.advance(DAY)
    sender.run_once()
    assert center.list() == []
    assert sender.status()["authRejectedAt"] is None

    env.respond(401)
    env.add_clip("c2")
    env.clock.advance(DAY)
    sender.run_once()
    assert len(center.sent) == 2


def test_401_on_logs_also_counts(env, center):
    env.configure(labels=False, logs=True)
    env.outbox.append({"ts": "t", "level": "ERROR", "message": "m"})
    env.respond(401)
    env.sender(notices=center).run_once()
    assert kinds(center) == [AUTH_REJECTED]


@pytest.mark.parametrize("failure", [500, 403, 429, httpx.ConnectError("refused")])
def test_other_failures_do_not_claim_the_connection_info_changed(env, center, failure):
    env.add_clip("c1")
    env.respond(failure)
    sender = env.sender(notices=center)
    sender.run_once()
    assert center.list() == [] and sender.status()["authRejectedAt"] is None


def test_401_on_a_diagnostic_send_posts_the_notice_and_success_clears_it(env, center):
    env.respond(401)
    sender = env.sender(notices=center)
    assert sender.send_diagnostics()["ok"] is False
    assert kinds(center) == [AUTH_REJECTED]
    env.respond(200)
    assert sender.send_diagnostics()["ok"] is True
    assert center.list() == []


def test_401_on_a_delete_request_posts_the_notice(env, center):
    env.respond(401)
    assert env.sender(notices=center).delete_remote()["ok"] is False
    assert kinds(center) == [AUTH_REJECTED]


def test_restored_quietly_after_a_restart_while_the_state_still_says_rejected(env, center):
    env.add_clip("c1")
    env.respond(401)
    env.sender(notices=NoticeCenter()).run_once()

    fresh = env.sender(notices=center)
    fresh.restore_notice()
    assert kinds(center) == [AUTH_REJECTED]
    assert center.sent == []


def test_restore_does_nothing_when_not_rejected(env, center):
    env.sender(notices=center).restore_notice()
    assert center.list() == []


def test_state_flag_survives_a_corrupt_or_old_state_file(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"labels": {"failures": 2}}', encoding="utf-8")
    state = TelemetryState(path)
    assert state.auth_rejected_at() is None
    assert state.mark_auth_rejected(5.0) is True
    assert state.mark_auth_rejected(6.0) is False
    assert state.auth_rejected_at() == 5.0
    assert state.kind("labels")["failures"] == 2
    assert state.clear_auth_rejected() is True
    assert state.clear_auth_rejected() is False
