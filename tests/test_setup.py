import os
import stat

import pytest
from telethon.errors import ApiIdInvalidError

from telegramcleaner import config, wizard

HASH = "0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    home = tmp_path / "home"
    elsewhere = tmp_path / "elsewhere"
    home.mkdir()
    elsewhere.mkdir()
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    monkeypatch.chdir(elsewhere)
    return home


def test_setup_catches_typos_and_is_remembered(answers, home):
    answers += ["my id", HASH, "123", "123", HASH.upper() + " "]
    saved = wizard.run_setup_wizard()
    assert (saved.api_id, saved.api_hash) == (123, HASH)
    assert config.load_config() == saved
    assert saved.session_path.parent == home / ".telegramcleaner"


@pytest.mark.skipif(os.name == "nt", reason="Windows has no file modes")
def test_keys_are_private(home):
    config.save_config(1, HASH)
    assert stat.S_IMODE((home / ".telegramcleaner" / ".env").stat().st_mode) == 0o600
    assert stat.S_IMODE((home / ".telegramcleaner").stat().st_mode) == 0o700


def test_settings_from_older_versions_still_work(tmp_path):
    (tmp_path / "elsewhere" / ".env").write_text(
        f"TELEGRAM_API_ID=7\nTELEGRAM_API_HASH={HASH}\nSESSION_NAME=old\n"
    )
    loaded = config.load_config()
    assert loaded.api_id == 7
    assert loaded.session_path == tmp_path / "elsewhere" / "old"


def test_someone_elses_env_file_is_ignored(tmp_path):
    (tmp_path / "elsewhere" / ".env").write_text("DATABASE_URL=postgres://\n")
    assert config.load_config() is None


class FakeLogin:
    """Stands in for TelegramClient during login."""

    problems: list[Exception] = []
    made: list["FakeLogin"] = []

    def __init__(self, session, api_id, api_hash, **_):
        self.api_id = api_id
        self.authorized = self.disconnected = False
        self.made.append(self)

    async def connect(self):
        pass

    async def disconnect(self):
        self.disconnected = True

    async def is_user_authorized(self):
        return self.authorized

    async def start(self, *, phone, code_callback, password):
        if self.problems:
            raise self.problems.pop(0)
        self.typed = (phone(), code_callback())

    async def get_me(self):
        return None


async def test_wrong_keys_are_asked_again(answers, monkeypatch):
    monkeypatch.setattr(wizard, "TelegramClient", FakeLogin)
    monkeypatch.setattr(FakeLogin, "problems", [ApiIdInvalidError(None)])
    monkeypatch.setattr(FakeLogin, "made", [])
    answers += ["1", HASH, "2", HASH, "98765", "+91 98765 43210", "12345"]
    client = await wizard.log_in()
    assert [c.api_id for c in FakeLogin.made] == [1, 2]
    assert FakeLogin.made[0].disconnected
    assert client.typed == ("+91 98765 43210", "12345")
    assert config.load_config().api_id == 2


async def test_wrong_code_ends_politely(answers, monkeypatch):
    monkeypatch.setattr(wizard, "TelegramClient", FakeLogin)
    monkeypatch.setattr(FakeLogin, "problems", [RuntimeError("3 consecutive sign-in attempts failed")])
    answers += ["1", HASH]
    with pytest.raises(wizard.CleanerError, match="Wrong code three times"):
        await wizard.log_in()
