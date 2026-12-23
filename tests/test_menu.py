import asyncio
import time
from types import SimpleNamespace

import pytest
from fakes import FakeClient, channel, message
from telethon.tl import types

from telegramcleaner import cli
from telegramcleaner.cleaner import TelegramCleaner
from telegramcleaner.menu import next_day, parse_day, run_menu


@pytest.mark.parametrize("answer", ["", "y", "yes", "delete"])
async def test_nothing_happens_without_the_magic_word(answers, answer, capsys):
    client = FakeClient(message(i) for i in range(1, 11))
    answers += ["1", "1", "n", answer, "", "q"]
    assert await run_menu(TelegramCleaner(client)) == 0
    assert len(client.ids) == 10
    assert "Cancelled" in capsys.readouterr().out


async def test_wipe_everything_from_the_menu(answers, capsys):
    client = FakeClient(message(i) for i in range(1, 11))
    answers += ["7", "x", "1", "1", "n", "DELETE", "", "q"]
    await run_menu(TelegramCleaner(client))
    assert client.ids == []
    assert "10 messages will be deleted from My Channel" in capsys.readouterr().out


async def test_newest_and_keep_pinned_from_the_menu(answers):
    client = FakeClient(message(i, pinned=i == 9) for i in range(1, 11))
    answers += ["1", "2", "lots", "3", "y", "DELETE", "", "q"]
    await run_menu(TelegramCleaner(client))
    assert client.ids == [1, 2, 3, 4, 5, 6, 9]


async def test_dates_from_the_menu_include_the_last_day(answers):
    client = FakeClient(message(i, day=i) for i in range(1, 11))
    answers += ["1", "3", "31/01/2024", "2024-06-03", "2024-06-05", "n", "DELETE", "", "q"]
    await run_menu(TelegramCleaner(client))
    assert client.ids == [1, 2, 6, 7, 8, 9, 10]


async def test_back_and_empty_account(answers, capsys):
    client = FakeClient([message(1)])
    answers += ["1", "b", "q"]
    await run_menu(TelegramCleaner(client))
    assert client.ids == [1]

    answers += ["1", "q"]
    await run_menu(TelegramCleaner(FakeClient(chats=[channel(creator=False)])))
    assert "You don't own any channel or group" in capsys.readouterr().out


async def test_owned_and_admin_chats_are_shown_apart(answers, capsys):
    rights = types.ChatAdminRights(post_messages=True)
    client = FakeClient(
        [message(1)], chats=[channel("Theirs", creator=False, admin_rights=rights), channel("Mine")]
    )
    answers += ["2", "q"]
    await run_menu(TelegramCleaner(client))
    output = capsys.readouterr().out
    assert output.index("You own") < output.index("1. Mine") < output.index("You're an admin in")
    assert "2. Theirs @mychannel (channel) - can't clean" in output
    assert "Ask its owner" in output
    assert client.ids == [1]


@pytest.mark.skipif(not hasattr(time, "tzset"), reason="needs tzset")
def test_days_follow_the_local_clock(monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    time.tzset()
    day = parse_day("2024-01-31")
    assert day.isoformat() == "2024-01-31T00:00:00+05:30"
    assert next_day(day).isoformat() == "2024-02-01T00:00:00+05:30"
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def run_cli(monkeypatch, tmp_path):
    client = FakeClient(message(i) for i in range(1, 11))
    client.disconnect = _nothing

    async def log_in():
        return client

    monkeypatch.setattr(cli, "log_in", log_in)
    monkeypatch.setattr(cli, "app_dir", lambda: tmp_path)

    def run(*arguments):
        monkeypatch.setattr("sys.argv", ["telegramcleaner", *arguments])
        return cli.main()

    return SimpleNamespace(run=run, client=client, folder=tmp_path)


async def _nothing():
    return None


def test_dry_run_never_asks_or_deletes(run_cli):
    assert run_cli.run("deleteall", "@mychannel", "--dry-run") == 0
    assert run_cli.run("delete", "5", "@mychannel", "--dry-run") == 0
    assert len(run_cli.client.ids) == 10


@pytest.mark.parametrize("command", [["deleteall"], ["clean"], ["delete", "4"]])
def test_every_command_asks_first(run_cli, answers, command):
    answers += ["y"]
    assert run_cli.run(*command, "@mychannel") == 1
    assert len(run_cli.client.ids) == 10

    answers += ["DELETE"]
    assert run_cli.run(*command, "@mychannel") == 0
    assert len(run_cli.client.ids) == (6 if "4" in command else 0)


def test_problems_are_explained(run_cli, capsys):
    assert run_cli.run("deleteall", "@typo") == 1
    assert "Can't find '@typo'" in capsys.readouterr().out

    for offline in (ConnectionError("offline"), asyncio.IncompleteReadError(b"", 4)):
        run_cli.client.errors = [offline]
        assert run_cli.run("deleteall", "@mychannel") == 1
        assert "Can't reach Telegram" in capsys.readouterr().out

    run_cli.client.errors = [KeyError("bug")]
    assert run_cli.run("deleteall", "@mychannel") == 1
    assert "not your fault" in capsys.readouterr().out
    assert "KeyError" in (run_cli.folder / "error.log").read_text()


@pytest.mark.parametrize(
    "arguments",
    [["da", "@a"], ["d", "4", "@a"], ["delete", "0", "@a"], ["deleteall", "@a", "--after", "June"]],
)
def test_bad_options_are_refused(run_cli, arguments):
    with pytest.raises(SystemExit):
        run_cli.run(*arguments)
