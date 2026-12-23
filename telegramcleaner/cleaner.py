"""Finds messages and deletes them. Knows nothing about menus or commands."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from telethon import TelegramClient, utils
from telethon.errors import (
    BadRequestError,
    ChannelPrivateError,
    ChatAdminRequiredError,
    FloodWaitError,
    ForbiddenError,
)
from telethon.tl import types

BATCH_SIZE = 100  # Telegram's own limit for one delete request


class CleanerError(Exception):
    """A problem with a message that is safe to show to the user as it is."""


class Stopped(Exception):
    """Raised inside a run when the user asked it to stop."""


@dataclass(frozen=True, slots=True)
class Chat:
    entity: Any
    title: str
    kind: str
    is_owner: bool = False
    can_delete: bool = True

    def __str__(self) -> str:
        return f"{self.title} ({self.kind})"


@dataclass(frozen=True, slots=True)
class Filters:
    limit: int | None = None
    before: datetime | None = None
    after: datetime | None = None
    media_only: bool = False
    skip_pinned: bool = False
    own_only: bool = False

    @property
    def is_everything(self) -> bool:
        return self == Filters()

    def matches(self, message: Any) -> bool:
        if self.skip_pinned and getattr(message, "pinned", False):
            return False
        # Link previews, polls and locations are "media" to Telegram, but nobody calls them that.
        if self.media_only and not isinstance(
            getattr(message, "media", None), (types.MessageMediaPhoto, types.MessageMediaDocument)
        ):
            return False
        if self.own_only and not message.out:
            return False
        if self.before is not None and message.date >= self.before:
            return False
        return self.after is None or message.date >= self.after


@dataclass(frozen=True, slots=True)
class Plan:
    """What will be deleted. Made first, shown to the user, and only then carried out."""

    chat: Chat
    count: int
    newest_id: int
    ids: list[int] | None = None  # None means every message up to newest_id


@dataclass(slots=True)
class Progress:
    total: int = 0
    deleted: int = 0
    failed: int = 0

    @property
    def done(self) -> int:
        return self.deleted + self.failed


@dataclass(slots=True)
class Result:
    deleted: int
    failed: int
    stopped: bool
    left: int | None = None  # only counted after a full wipe


def _ignore(_: Any) -> None:
    return None


@dataclass(slots=True)
class TelegramCleaner:
    client: TelegramClient
    on_wait: Callable[[int], None] = _ignore
    progress: Progress = field(default_factory=Progress)
    paused: bool = False
    stop_requested: bool = False

    async def my_chats(self) -> list[Chat]:
        """Every channel and group this account owns, then every one where it is an admin."""
        dialogs = await self._call(lambda: self.client.get_dialogs())
        chats = [describe_chat(dialog.entity) for dialog in dialogs if runs(dialog.entity)]
        return sorted(chats, key=lambda chat: (not chat.is_owner, chat.title.casefold()))

    async def find_chat(self, reference: str) -> Chat:
        is_id = re.fullmatch(r"-?\d+", reference.strip()) is not None
        target: str | int = int(reference) if is_id else reference.strip()
        try:
            try:
                entity = await self._call(lambda: self.client.get_entity(target))
            except ValueError:
                if not is_id:
                    raise
                # Telegram only accepts an ID after it has shown us the chat once.
                await self._call(lambda: self.client.get_dialogs())
                entity = await self._call(lambda: self.client.get_entity(target))
        except (ValueError, BadRequestError, ForbiddenError) as error:
            raise CleanerError(
                f"Can't find '{reference}'. Check the spelling, and that this account is in it."
            ) from error
        return describe_chat(entity)

    async def plan(
        self,
        chat: Chat,
        filters: Filters,
        *,
        up_to: int | None = None,
        on_scan: Callable[[int], None] = _ignore,
    ) -> Plan:
        """Work out what would be deleted, without deleting it. `up_to` ignores newer messages."""
        latest = await self._call(
            lambda: self.client.get_messages(chat.entity, limit=1, offset_id=(up_to + 1) if up_to else 0)
        )
        if not latest:
            return Plan(chat, 0, 0, [])
        newest_id = latest[0].id
        if filters.is_everything:
            # The total covers the whole chat, including the command message that up_to leaves out.
            return Plan(chat, latest.total - (1 if up_to else 0), newest_id)

        ids: list[int] = []
        async for batch in self._find(chat, filters, newest_id):
            ids.extend(batch)
            on_scan(len(ids))
        return Plan(chat, len(ids), newest_id, ids)

    async def run(self, plan: Plan, on_progress: Callable[[Progress], None] = _ignore) -> Result:
        self.progress = progress = Progress(total=plan.count)
        batches = (
            self._find(plan.chat, Filters(), plan.newest_id) if plan.ids is None else _in_batches(plan.ids)
        )
        try:
            async for ids in batches:
                await self._checkpoint()
                deleted = await self._delete(plan.chat, ids)
                progress.deleted += deleted
                progress.failed += len(ids) - deleted
                on_progress(progress)
            left = await self._count_left(plan) if plan.ids is None else None
        except Stopped:
            return Result(progress.deleted, progress.failed, stopped=True)
        except (ChatAdminRequiredError, ChannelPrivateError) as error:
            raise CleanerError(
                f"Telegram won't let this account delete messages in {plan.chat.title}. "
                "It needs to be an admin with the 'Delete messages' right."
            ) from error
        return Result(progress.deleted, progress.failed, stopped=False, left=left)

    async def _count_left(self, plan: Plan) -> int:
        remaining = await self._call(
            lambda: self.client.get_messages(plan.chat.entity, limit=1, offset_id=plan.newest_id + 1)
        )
        return remaining.total if remaining else 0

    async def _find(self, chat: Chat, filters: Filters, newest_id: int) -> AsyncIterator[list[int]]:
        """Yield matching message IDs in batches, newest first."""
        offset_id = newest_id + 1
        found = 0
        while True:
            messages = await self._call(
                lambda offset=offset_id: self.client.get_messages(  # type: ignore[misc]
                    chat.entity, limit=BATCH_SIZE, offset_id=offset
                )
            )
            if not messages:
                return
            offset_id = messages[-1].id
            ids = [message.id for message in messages if filters.matches(message)]
            if filters.limit is not None:
                ids = ids[: filters.limit - found]
            if ids:
                found += len(ids)
                yield ids
            if filters.limit is not None and found >= filters.limit:
                return
            if filters.after is not None and messages[-1].date < filters.after:
                return

    async def _delete(self, chat: Chat, ids: list[int]) -> int:
        """Delete a batch and return how many went. One stubborn message must not save the rest."""
        try:
            await self._call(lambda: self.client.delete_messages(chat.entity, ids, revoke=True))
            return len(ids)
        except (ChatAdminRequiredError, ChannelPrivateError):
            raise
        except (BadRequestError, ForbiddenError):
            if len(ids) == 1:
                return 0

        deleted = 0
        for message_id in ids:
            await self._checkpoint()
            deleted += await self._delete(chat, [message_id])
        return deleted

    async def _checkpoint(self) -> None:
        while self.paused and not self.stop_requested:
            await asyncio.sleep(0.5)
        if self.stop_requested:
            raise Stopped

    async def _call(self, request: Callable[[], Awaitable[Any]]) -> Any:
        """Send a request, waiting as long as Telegram asks when it says to slow down."""
        while True:
            try:
                return await request()
            except FloodWaitError as error:
                self.on_wait(error.seconds)
                for _ in range(error.seconds + 1):
                    if self.stop_requested:
                        raise Stopped from None
                    await asyncio.sleep(1)


def describe_chat(entity: Any) -> Chat:
    title = utils.get_display_name(entity) or str(getattr(entity, "id", "unknown"))
    username = getattr(entity, "username", None)
    if username:
        title = f"{title} @{username}"
    if not isinstance(entity, (types.Channel, types.Chat)):
        return Chat(entity, title, "private chat")
    is_channel = isinstance(entity, types.Channel) and entity.broadcast
    can_delete = bool(entity.creator or (entity.admin_rights and entity.admin_rights.delete_messages))
    return Chat(entity, title, "channel" if is_channel else "group", bool(entity.creator), can_delete)


def runs(entity: Any) -> bool:
    """Whether this account is the owner or an admin there."""
    if not isinstance(entity, (types.Channel, types.Chat)) or entity.left:
        return False
    if isinstance(entity, types.Chat) and entity.deactivated:  # an old group that became a supergroup
        return False
    return bool(entity.creator or entity.admin_rights)


async def _in_batches(ids: list[int]) -> AsyncIterator[list[int]]:
    for start in range(0, len(ids), BATCH_SIZE):
        yield ids[start : start + BATCH_SIZE]
