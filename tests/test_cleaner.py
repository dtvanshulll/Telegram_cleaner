from datetime import datetime, timezone

import pytest
from fakes import FILE, LINK_PREVIEW, PHOTO, FakeClient, channel, message
from telethon.errors import ChatAdminRequiredError, FloodWaitError
from telethon.tl import types

from telegramcleaner.cleaner import CleanerError, Filters, TelegramCleaner, describe_chat


async def wipe(client, filters=None, **plan_options):
    cleaner = TelegramCleaner(client)
    plan = await cleaner.plan(describe_chat(client.chats[0]), filters or Filters(), **plan_options)
    return plan, await cleaner.run(plan)


async def test_planning_deletes_nothing():
    client = FakeClient(message(i) for i in range(1, 251))
    cleaner = TelegramCleaner(client)
    chat = describe_chat(channel())
    assert (await cleaner.plan(chat, Filters())).count == 250
    assert (await cleaner.plan(chat, Filters(limit=120))).count == 120
    assert client.batches == []


async def test_full_wipe_goes_in_batches():
    client = FakeClient(message(i) for i in range(1, 251))
    _, result = await wipe(client)
    assert client.ids == []
    assert [len(batch) for batch in client.batches] == [100, 100, 50]
    assert (result.deleted, result.failed, result.left) == (250, 0, 0)


async def test_messages_posted_after_the_count_survive():
    client = FakeClient(message(i) for i in range(1, 11))
    cleaner = TelegramCleaner(client)
    plan = await cleaner.plan(describe_chat(channel()), Filters())
    client.messages.append(message(11))
    await cleaner.run(plan)
    assert client.ids == [11]


async def test_newest_n():
    client = FakeClient(message(i) for i in range(1, 301))
    plan, _ = await wipe(client, Filters(limit=150))
    assert plan.count == 150
    assert client.ids == list(range(1, 151))


async def test_newest_n_counts_only_matches():
    client = FakeClient(message(i, media=PHOTO if i % 2 else None) for i in range(1, 11))
    await wipe(client, Filters(limit=3, media_only=True))
    assert client.ids == [1, 2, 3, 4, 6, 8, 10]


async def test_dates_include_after_and_exclude_before():
    client = FakeClient(message(i, day=i) for i in range(1, 11))
    after = datetime(2024, 6, 3, tzinfo=timezone.utc)
    before = datetime(2024, 6, 6, tzinfo=timezone.utc)
    await wipe(client, Filters(after=after, before=before))
    assert client.ids == [1, 2, 6, 7, 8, 9, 10]


async def test_media_only_spares_link_previews():
    client = FakeClient(
        [message(1, media=PHOTO), message(2, media=FILE), message(3, media=LINK_PREVIEW), message(4)]
    )
    await wipe(client, Filters(media_only=True))
    assert client.ids == [3, 4]


async def test_pinned_and_other_peoples_messages_can_be_kept():
    client = FakeClient([message(1, pinned=True), message(2, out=False), message(3)])
    await wipe(client, Filters(skip_pinned=True, own_only=True))
    assert client.ids == [1, 2]


async def test_one_stubborn_message_does_not_save_the_rest():
    client = FakeClient(message(i) for i in range(1, 11))
    client.undeletable = {4}
    _, result = await wipe(client)
    assert client.ids == [4]
    assert (result.deleted, result.failed, result.left) == (9, 1, 1)


async def test_no_rights_stops_at_once():
    client = FakeClient(message(i) for i in range(1, 11))
    cleaner = TelegramCleaner(client)
    plan = await cleaner.plan(describe_chat(channel()), Filters(limit=5))
    client.errors = [ChatAdminRequiredError(None)]
    with pytest.raises(CleanerError, match="Delete messages"):
        await cleaner.run(plan)
    assert client.batches == []


async def test_waits_when_telegram_says_so(no_sleep):
    client = FakeClient(message(i) for i in range(1, 11))
    client.errors = [FloodWaitError(None, capture=7)]
    waits = []
    cleaner = TelegramCleaner(client, on_wait=waits.append)
    plan = await cleaner.plan(describe_chat(channel()), Filters())
    assert plan.count == 10
    assert waits == [7]
    assert sum(no_sleep) == 8


async def test_stop_halfway():
    client = FakeClient(message(i) for i in range(1, 251))
    cleaner = TelegramCleaner(client)
    plan = await cleaner.plan(describe_chat(channel()), Filters())

    def stop(_):
        cleaner.stop_requested = True

    result = await cleaner.run(plan, stop)
    assert result.stopped
    assert result.deleted == 100
    assert len(client.ids) == 150


async def test_stop_works_during_a_wait(no_sleep):
    client = FakeClient(message(i) for i in range(1, 11))
    cleaner = TelegramCleaner(client)
    plan = await cleaner.plan(describe_chat(channel()), Filters(limit=5))
    client.errors = [FloodWaitError(None, capture=3600)]
    cleaner.on_wait = lambda _: setattr(cleaner, "stop_requested", True)
    assert (await cleaner.run(plan)).stopped
    assert client.batches == []


async def test_find_chat():
    cleaner = TelegramCleaner(FakeClient())
    assert str(await cleaner.find_chat(" @mychannel ")) == "My Channel @mychannel (channel)"
    assert (await cleaner.find_chat("100")).title == "My Channel @mychannel"
    with pytest.raises(CleanerError, match="Can't find"):
        await cleaner.find_chat("@typo")


async def test_lists_owned_then_admin_chats_and_nothing_else():
    rights = types.ChatAdminRights
    client = FakeClient(
        chats=[
            channel("Just reading", creator=False),
            channel("B admin", creator=False, admin_rights=rights(delete_messages=True)),
            channel("Z mine", broadcast=False),
            channel("A posts only", creator=False, admin_rights=rights(post_messages=True)),
            channel("a mine"),
            channel("Left it", left=True),
            types.User(id=1, first_name="Friend"),
        ]
    )
    chats = await TelegramCleaner(client).my_chats()
    assert [(c.title.removesuffix(" @mychannel"), c.kind, c.is_owner, c.can_delete) for c in chats] == [
        ("a mine", "channel", True, True),
        ("Z mine", "group", True, True),
        ("A posts only", "channel", False, False),
        ("B admin", "channel", False, True),
    ]
