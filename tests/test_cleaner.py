from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from telegramcleaner.cleaner import (
    ChannelCleanupResult,
    TelegramCleaner,
    _extract_floodwait_seconds,
)
from telegramcleaner.config import CleanerConfig, config_from_dict, parse_channels_input


class StubTeleBridgeClient:
    """Replaces UnifiedClient so no network or TeleBridge startup is needed."""

    def __init__(self) -> None:
        self.deleted: list[list[int]] = []
        self.sent: list[str] = []
        self.flood_wait: int | None = None

    async def safe_request(self, operation, *, label: str = "request", backend: str = "unknown", **kwargs):
        if self.flood_wait is not None:
            wait, self.flood_wait = self.flood_wait, None
            raise FakeFloodWaitError(wait)
        return await operation()


class FakeFloodWaitError(Exception):
    def __init__(self, seconds: int) -> None:
        super().__init__(f"FloodWait {seconds}")
        self.seconds = seconds


class TotalList(list):
    """Mimics telethon's TotalList, which carries the chat's full message count."""

    def __init__(self, items, total: int) -> None:
        super().__init__(items)
        self.total = total


class StubTelethonClient:
    """Replaces the Telethon client for message fetch/delete calls."""

    def __init__(self, messages=None):
        self.messages = messages or []
        self.deleted: list[list[int]] = []
        self.edits: list[tuple[int, int, str]] = []
        self.sent_messages: list[tuple[int, str]] = []

    async def get_messages(self, entity, *, limit=100, min_id=0, max_id=None, reverse=False, ids=None):
        if ids is not None:
            return []
        pool = [m for m in self.messages if m.id > min_id]
        if max_id is not None:
            pool = [m for m in pool if m.id < max_id]
        pool.sort(key=lambda m: m.id, reverse=not reverse)
        return TotalList(pool[:limit], total=len(self.messages))

    async def get_entity(self, reference):
        return SimpleNamespace(id=100, username="testchannel", title="Test Channel")

    async def delete_messages(self, entity, message_ids, revoke=True):
        self.deleted.append(list(message_ids))
        return len(message_ids)

    async def edit_message(self, chat_id, message_id, text):
        self.edits.append((chat_id, message_id, text))
        return True

    async def send_message(self, chat_id, text, reply_to=None):
        self.sent_messages.append((chat_id, text))
        return SimpleNamespace(id=999)


def make_message(
    message_id: int,
    *,
    date: datetime | None = None,
    media: object | None = None,
    pinned: bool = False,
    out: bool = True,
) -> SimpleNamespace:
    return SimpleNamespace(
        id=message_id,
        date=date or datetime(2024, 6, 15, tzinfo=timezone.utc),
        media=media,
        pinned=pinned,
        out=out,
        text=f"message {message_id}",
    )


def make_cleaner(**kwargs) -> TelegramCleaner:
    messages = kwargs.pop("_messages", None)
    config = CleanerConfig(api_id=1, api_hash="h" * 32, session_name="test")
    cleaner = TelegramCleaner(config, **kwargs)
    cleaner.app.client = StubTeleBridgeClient()  # type: ignore[assignment]
    cleaner._user_client = StubTelethonClient(messages=messages)
    cleaner._self_user_id = 1
    cleaner._started = True
    return cleaner


def make_event(chat_id=100, message_id=50, text="da"):
    async def get_input_chat():
        return "entity"

    async def get_chat():
        return SimpleNamespace(id=chat_id, username="testchannel", title="Test Channel")

    return SimpleNamespace(
        out=True,
        sender_id=1,
        chat_id=chat_id,
        raw_text=text,
        message=SimpleNamespace(id=message_id),
        get_input_chat=get_input_chat,
        get_chat=get_chat,
    )


# --- config -----------------------------------------------------------------


def test_parse_channels_input_deduplicates_and_strips():
    assert parse_channels_input(" @a , @b ,@a, ") == ("@a", "@b")


def test_config_from_dict_parses_credentials():
    config = config_from_dict({"api_id": "123", "api_hash": "abc", "session_name": "sess"})
    assert config.api_id == 123
    assert config.api_hash == "abc"
    assert config.session_name == "sess"
    assert config.channels == ()


def test_config_from_dict_rejects_bad_api_id():
    with pytest.raises(ValueError, match="integer"):
        config_from_dict({"api_id": "not-a-number", "api_hash": "abc"})


# --- pure helpers -----------------------------------------------------------


def test_parse_command_aliases():
    cleaner = make_cleaner()
    assert cleaner._parse_command("da") == ("deleteall", None)
    assert cleaner._parse_command("d 100") == ("delete", "100")
    assert cleaner._parse_command("c @channel") == ("clean", "@channel")
    assert cleaner._parse_command("status") == ("status", None)
    assert cleaner._parse_command("unknown_command") is None
    assert cleaner._parse_command("") is None


def test_extract_floodwait_seconds():
    assert _extract_floodwait_seconds(FakeFloodWaitError(42)) == 42
    assert _extract_floodwait_seconds(ValueError("nope")) is None


def test_chunked_splits_batches():
    cleaner = make_cleaner()
    assert cleaner._chunked([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]
    assert cleaner._chunked([], 3) == []


def test_render_status_lifecycle_and_percent():
    cleaner = make_cleaner()
    text = cleaner._render_status(
        {"running": True, "paused": False, "stopping": False, "current_channel": "@a",
         "deleted": 50, "failed": 0, "total": 200},
        header="Cleanup in progress",
    )
    assert "State: running" in text
    assert "Channel: @a" in text
    assert "Progress: 25.00%" in text


# --- filters ----------------------------------------------------------------


def test_message_filters_before_after_media_pinned_own():
    cleaner = make_cleaner(before=datetime(2024, 6, 10), after=datetime(2024, 6, 1))
    assert cleaner._matches_filters(make_message(1, date=datetime(2024, 6, 5, tzinfo=timezone.utc)))
    assert not cleaner._matches_filters(make_message(2, date=datetime(2024, 6, 20, tzinfo=timezone.utc)))
    assert not cleaner._matches_filters(make_message(3, date=datetime(2024, 5, 1, tzinfo=timezone.utc)))

    media_cleaner = make_cleaner(media_only=True)
    assert media_cleaner._matches_filters(make_message(1, media="photo"))
    assert not media_cleaner._matches_filters(make_message(2, media=None))

    pinned_cleaner = make_cleaner(skip_pinned=True)
    assert not pinned_cleaner._matches_filters(make_message(1, pinned=True))

    own_cleaner = make_cleaner(own_only=True)
    assert own_cleaner._matches_filters(make_message(1, out=True))
    assert not own_cleaner._matches_filters(make_message(2, out=False))


def test_naive_dates_normalized_to_utc():
    cleaner = make_cleaner(before=datetime(2024, 6, 10))
    assert cleaner.before is not None
    assert cleaner.before.tzinfo is not None


# --- dry run ----------------------------------------------------------------


@pytest.mark.asyncio
async def test_dry_run_counts_without_deleting():
    messages = [make_message(i) for i in range(1, 6)]
    cleaner = make_cleaner(dry_run=True, _messages=messages)

    deleted = await cleaner._delete_batch("entity", "@channel", [1, 2, 3])

    assert deleted == 3
    assert cleaner._user_client.deleted == []


@pytest.mark.asyncio
async def test_real_delete_batch_calls_client():
    cleaner = make_cleaner()

    deleted = await cleaner._delete_batch("entity", "@channel", [1, 2, 3])

    assert deleted == 3
    assert cleaner._user_client.deleted == [[1, 2, 3]]


# --- deleteall confirmation flow ---------------------------------------------


@pytest.mark.asyncio
async def test_deleteall_requires_confirmation_before_deleting():
    messages = [make_message(i) for i in range(1, 4)]
    cleaner = make_cleaner(_messages=messages)

    await cleaner._handle_command_event(make_event(text="da"))

    # First 'da' must NOT delete anything; it must ask for confirmation.
    assert cleaner._user_client.deleted == []
    assert cleaner._pending_deletion is not None
    assert any("cannot be undone" in text.lower() for _, text in cleaner._user_client.sent_messages)

    await cleaner._handle_command_event(make_event(text="yes"))

    # The cleanup runs as a background task; wait for it to finish.
    if cleaner._cleanup_task is not None:
        await cleaner._cleanup_task

    assert cleaner._user_client.deleted
    assert cleaner._pending_deletion is None


@pytest.mark.asyncio
async def test_deleteall_cancel_reply_aborts():
    cleaner = make_cleaner()

    await cleaner._handle_command_event(make_event(text="da"))
    await cleaner._handle_command_event(make_event(text="no"))

    assert cleaner._pending_deletion is None
    assert cleaner._user_client.deleted == []


@pytest.mark.asyncio
async def test_confirmation_expiry_blocks_deletion():
    cleaner = make_cleaner()
    await cleaner._handle_command_event(make_event(text="da"))
    cleaner._pending_deletion["created"] -= 3600  # simulate a long-gone confirmation

    await cleaner._handle_command_event(make_event(text="yes"))

    assert cleaner._user_client.deleted == []
    assert cleaner._pending_deletion is None


# --- cleanup runs -------------------------------------------------------------


@pytest.mark.asyncio
async def test_clean_recent_respects_limit_and_filters():
    messages = [make_message(i, media=("photo" if i % 2 else None)) for i in range(1, 11)]
    cleaner = make_cleaner(media_only=True, _messages=messages)

    result = await cleaner.clean_last_n("@channel", 4)

    assert result.total_messages == 4
    deleted_ids = sorted(message_id for batch in cleaner._user_client.deleted for message_id in batch)
    assert deleted_ids == [3, 5, 7, 9]  # odd ids carry media in this fixture


@pytest.mark.asyncio
async def test_clean_all_reports_result():
    messages = [make_message(i) for i in range(1, 4)]
    cleaner = make_cleaner(_messages=messages)

    result = await cleaner.clean_channel("@channel")

    assert isinstance(result, ChannelCleanupResult)
    assert result.deleted_messages == 3
    assert result.error is None
