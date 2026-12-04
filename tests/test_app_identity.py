from pathlib import Path

from lumia_briefing_room import app_identity


def test_app_id_is_set_only_when_running_from_source():
    assert app_identity.app_id(frozen=False) == "LumiaBriefingRoom.Dev"
    assert app_identity.app_id(frozen=True) is None


def test_registration_names_the_app_and_points_at_its_icon():
    assert app_identity.registration(Path("C:/data/app.ico")) == {
        "DisplayName": "루미아 브리핑룸",
        "IconUri": str(Path("C:/data/app.ico")),
    }


def test_registration_without_an_icon_only_names_the_app():
    assert app_identity.registration(None) == {"DisplayName": "루미아 브리핑룸"}


def test_claim_does_nothing_in_a_built_app():
    calls = []
    app_identity.claim(frozen=True, register=lambda *a: calls.append(a), set_process_id=calls.append)
    assert calls == []


def test_claim_registers_before_setting_the_process_id_when_an_icon_is_given():
    calls = []
    app_identity.claim(
        icon=Path("C:/data/app.ico"),
        frozen=False,
        register=lambda app_id, values: calls.append(("register", app_id, values)),
        set_process_id=lambda app_id: calls.append(("set", app_id)),
    )
    assert calls == [
        ("register", "LumiaBriefingRoom.Dev", app_identity.registration(Path("C:/data/app.ico"))),
        ("set", "LumiaBriefingRoom.Dev"),
    ]


def test_claim_still_sets_the_process_id_when_registering_fails():
    calls = []

    def fail(app_id, values):
        raise OSError("denied")

    app_identity.claim(icon=Path("C:/data/app.ico"), frozen=False, register=fail, set_process_id=calls.append)
    assert calls == ["LumiaBriefingRoom.Dev"]
