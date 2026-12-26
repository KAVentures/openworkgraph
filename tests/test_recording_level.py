"""One choice of how much is recorded, over the separate switches. Nothing more is ever turned on without the person."""
from __future__ import annotations

import json

import pytest

from server import recording_level as level
from server import screen_capture_settings as screens
from server import setting_change, work_text_capture
from tests.test_captured_content import item, store  # noqa: F401  (store is a fixture)


@pytest.fixture()
def config(store, monkeypatch, tmp_path):  # noqa: F811
    path = tmp_path / "config.json"
    path.write_text("{}")
    monkeypatch.setattr(screens, "_config_path", lambda: path)
    monkeypatch.setattr(screens, "_pictures", lambda: tmp_path / "screenshots")
    monkeypatch.setattr(work_text_capture, "_POLICY", tmp_path / "work_text_policy.json")
    monkeypatch.setattr(work_text_capture, "_DB", tmp_path / "work_text_local.db")
    return path


def pick(name, **more):
    return level.choose({"level": name, "acknowledged": True, **more})


def test_standard_is_the_default_and_more_needs_the_persons_yes(config, store):  # noqa: F811
    now = level.current()
    assert now["level"] == "standard" and not any(now["parts"].values())
    assert not now["always_screen"] and not now["always_sound"]
    for wish in ({"level": "detailed"}, {"level": "everything"}, {"always_screen": True}):
        with pytest.raises(store.Declined):
            level.choose(wish)
    assert level.current() == now and config.read_text() == "{}"


@pytest.mark.parametrize("wish", [{}, [], {"level": "all"}, {"level": "standard", "x": True}, {"always_screen": 1}, {"level": None}])
def test_a_wrong_choice_changes_nothing(config, wish):
    if wish == {"level": None}:
        assert level.choose(wish)["level"] == "standard"
        return
    with pytest.raises(ValueError):
        level.choose(wish)
    assert config.read_text() == "{}"


def test_each_level_sets_its_parts_and_leaves_sound_transcripts_and_ai_alone(config, store):  # noqa: F811
    store.set_policy({"transcript": {"enabled": True, "acknowledged": True}})
    detailed = pick("detailed")
    assert detailed["level"] == "detailed"
    assert [name for name, on in detailed["parts"].items() if on] == ["work_text", "window_text"]
    everything = pick("everything")
    assert everything["level"] == "everything" and all(everything["parts"].values())
    policy = store.get_policy()
    assert not policy["sound"]["enabled"] and policy["transcript"]["enabled"]
    assert not any(kind["ai_read_enabled"] for kind in policy.values())
    assert not work_text_capture.get_policy()["ai_read_enabled"]
    saved = json.loads(config.read_text())
    assert saved["screen_capture_mode"] == "full" and saved["screen_text_ocr_enabled"] is True


def test_ai_reading_is_only_turned_on_when_chosen(config, store):  # noqa: F811
    pick("everything", ai_may_read=True)
    policy = store.get_policy()
    assert all(policy[kind]["ai_read_enabled"] for kind in ("clipboard", "window_text", "screen_text"))
    assert work_text_capture.get_policy()["ai_read_enabled"] and not policy["transcript"]["ai_read_enabled"]


def test_going_down_says_what_is_deleted_and_deletes_it(config, store):  # noqa: F811
    pick("everything")
    store.ingest(item())
    assert "copied text" in level.current()["deletes"]["detailed"] and "copied text" not in level.current()["deletes"]["everything"]
    assert level.choose({"level": "standard"})["level"] == "standard"
    assert not any(store.counts().values())


def test_one_part_turned_off_is_the_persons_own_mix(config, store):  # noqa: F811
    pick("everything")
    store.set_policy({"clipboard": {"enabled": False}})
    assert level.current()["level"] == "custom"


def test_always_recording_the_screen_needs_pictures_and_ends_with_them(config, store):  # noqa: F811
    with pytest.raises(store.Declined, match="pictures"):
        level.choose({"always_screen": True, "acknowledged": True})
    assert pick("everything", always_screen=True)["always_screen"] is True
    assert screens.current()["interval_seconds"] == 2
    assert level.choose({"always_screen": False})["always_screen"] is False
    level.choose({"always_screen": True, "acknowledged": True})
    pick("standard")
    assert pick("everything")["always_screen"] is False


def test_a_damaged_settings_file_changes_nothing(config, store):  # noqa: F811
    from shared.config_file import ConfigFileUnreadable
    config.write_text("{broken")
    with pytest.raises(ConfigFileUnreadable):
        pick("everything")
    assert not any(kind["enabled"] for kind in store.get_policy().values())


def test_an_ai_app_can_ask_for_it_but_the_person_sees_everything_it_does(config, store, monkeypatch):  # noqa: F811
    asked = []
    monkeypatch.setattr(setting_change.questions, "open_question", lambda *args: asked.append(args) or {"status": "question_opened"})
    monkeypatch.setattr("server.connections.unscoped_blocked", lambda: False)

    def ask(setting, on):
        return setting_change.request_change("http://127.0.0.1", setting_change.SettingChange(setting=setting, on=on))["status"]

    assert ask("record_everything", True) == ask("always_listen", True) == "question_opened"
    assert ask("always_record_screen", True) == "turn_on_screen_capture_first"
    assert ask("record_everything", False) == "already_off" and level.current()["level"] == "standard"
    page = setting_change.describe("record_everything", True)
    assert "every desktop app" in page["changes"][0] and "password or key" in page["changes"][-1]
    setting_change.answered("record_everything", True, True)
    store.ingest(item())
    assert level.current()["level"] == "everything"
    assert "copied text" in setting_change.describe("record_everything", False)["changes"][1]
    assert ask("always_record_screen", True) == "question_opened"
    setting_change.answered("always_record_screen", True, True)
    assert ask("always_record_screen", False) == "turned_off" and not level.current()["always_screen"]
    assert "never saved" in setting_change.describe("always_listen", True)["changes"][0]
    setting_change.answered("always_listen", True, True)
    assert level.current()["always_sound"]
