import json

import pytest

from src.service.schedule import Schedule, TimeWindow
from src.service.settings import LOG_FILE, Settings, SettingsStore, data_folder


@pytest.fixture
def store(tmp_path):
    (tmp_path / "old").mkdir()
    return SettingsStore(tmp_path / "data" / "BadUSBGuard", tmp_path / "old")


def test_first_start_without_an_old_version_uses_the_defaults(store):
    assert store.load() == Settings()
    assert store.path.exists() and store.notices == []


def test_everything_survives_saving_and_loading(store):
    settings = Settings(response="lock", min_confidence=0.5, close_to_tray=False, theme="dark",
                        last_self_check="2027-01-04T12:00:00", last_self_check_result="PASS",
                        schedule=Schedule("windows", [TimeWindow((4,), "22:00", "06:00")],
                                          True, "07:30"))
    assert store.save(settings)
    assert store.load() == settings
    assert store.notices == []


@pytest.mark.parametrize("old, new", [("popup", "popup_lock"), ("lock", "lock"),
                                      ("popup_and_lock", "lock"), ("log_only", "log_only")])
def test_old_config_is_taken_over_once(store, old, new):
    config = store.old_folder / "config.json"
    config.write_text(json.dumps({"response": old, "min_confidence": 0.9,
                                  "log_file": "my.csv"}))
    (store.old_folder / "my.csv").write_text("timestamp,verdict,confidence\n")
    settings = store.load()
    assert (settings.response, settings.min_confidence) == (new, 0.9)
    assert store.log_path.exists()
    assert config.exists()  # the command line version still uses it
    config.write_text(json.dumps({"min_confidence": 0.1}))
    assert store.load().min_confidence == 0.9


def test_migration_keeps_an_existing_log(store):
    (store.old_folder / LOG_FILE).write_text("old")
    store.folder.mkdir(parents=True)
    store.log_path.write_text("new")
    store.load()
    assert store.log_path.read_text() == "new"


def test_a_broken_old_config_gives_the_defaults_and_a_notice(store):
    (store.old_folder / "config.json").write_text("{oops")
    assert store.load() == Settings()
    assert len(store.notices) == 1


@pytest.mark.parametrize("content", [b"", b"{oops", b"[1, 2]", b"null", b"\xff\xfe\x00"])
def test_a_damaged_file_gives_the_defaults_and_keeps_a_copy(store, content):
    store.folder.mkdir(parents=True)
    store.path.write_bytes(content)
    assert store.load() == Settings()
    assert "damaged" in store.notices[0]
    assert (store.folder / "settings.damaged.json").read_bytes() == content


@pytest.mark.parametrize("name, bad", [
    ("response", "explode"), ("theme", "pink"), ("theme", None), ("theme", []), ("response", []), ("min_confidence", 2), ("min_confidence", True),
    ("max_block_minutes", 61), ("max_block_minutes", 2.5),
    ("max_block_minutes", True), ("block_keyboard", "yes"), ("close_to_tray", "yes"), ("schedule", 5),
    ("schedule", {"mode": "sometimes"}), ("schedule", {"mode": "windows", "windows": [None]}),
    ("schedule", {"windows": [{"days": [9], "start": "09:00", "end": "10:00"}]}),
    ("last_self_check", "yesterday"), ("last_self_check", 5),
    ("last_self_check", "2027-01-04T12:00:00+08:00")])
def test_one_bad_setting_does_not_lose_the_others(store, name, bad):
    store.folder.mkdir(parents=True)
    store.path.write_text(json.dumps({"start_minimised": True, "from_the_future": 1, name: bad}))
    assert store.load() == Settings(start_minimised=True)
    assert name in store.notices[0]


def test_settings_of_version_2_0_0_get_the_windows_theme(store):
    store.folder.mkdir(parents=True)
    store.path.write_text(json.dumps({"response": "lock", "close_to_tray": False}))
    settings = store.load()
    assert settings.theme == "system" and settings.response == "lock"
    assert store.notices == []


def test_saving_to_a_blocked_folder_is_reported(tmp_path):
    (tmp_path / "file").write_text("")
    store = SettingsStore(tmp_path / "file" / "inside", tmp_path)
    assert store.load() == Settings()
    assert not store.save(Settings())
    assert "could not be saved" in store.notices[-1]


def test_safe_defaults_for_the_keyboard_block():
    settings = Settings()
    assert (settings.block_keyboard, settings.allow_ignore, settings.max_block_minutes) == (
        True, False, 10)


def test_the_error_log_stays_small_and_shows_the_place(store):
    store.folder.mkdir(parents=True)
    (store.folder / "errors.log").write_text("x" * 200_000)
    try:
        raise RuntimeError("broken")
    except RuntimeError as error:
        store.log_error("Test", error)
    text = (store.folder / "errors.log").read_text()
    assert "Test: RuntimeError: broken  test_settings.py:" in text and len(text) < 200


def test_settings_live_in_appdata_on_windows(monkeypatch, tmp_path):
    monkeypatch.setattr("sys.platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert data_folder() == tmp_path / "BadUSBGuard"
