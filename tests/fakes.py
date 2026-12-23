"""An in-memory Telegram. No test ever talks to the real one."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from telethon.errors import MessageDeleteForbiddenError
from telethon.helpers import TotalList
from telethon.tl import types

PHOTO = types.MessageMediaPhoto()
FILE = types.MessageMediaDocument()
LINK_PREVIEW = types.MessageMediaWebPage(types.WebPageEmpty(1))


def channel(title="My Channel", *, id=100, username="mychannel", creator=True, admin_rights=None, **extra):
    return types.Channel(
        id=id,
        title=title,
        photo=types.ChatPhotoEmpty(),
        date=None,
        broadcast=extra.pop("broadcast", True),
        username=username,
        creator=creator,
        admin_rights=admin_rights,
        **extra,
    )


def message(id, *, day=1, media=None, pinned=False, out=True):
    date = datetime(2024, 6, day, 12, tzinfo=timezone.utc)
    return SimpleNamespace(id=id, date=date, media=media, pinned=pinned, out=out)


class FakeClient:
    def __init__(self, messages=(), *, chats=None):
        self.messages = list(messages)
        self.chats = chats or [channel()]
        self.undeletable: set[int] = set()
        self.errors: list[Exception] = []  # raised by the next requests, in order
        self.batches: list[list[int]] = []
        self.sent: list[SimpleNamespace] = []

    @property
    def ids(self):
        return sorted(m.id for m in self.messages)

    def _maybe_fail(self):
        if self.errors:
            raise self.errors.pop(0)

    async def get_dialogs(self):
        return [SimpleNamespace(entity=chat) for chat in self.chats]

    async def get_entity(self, reference):
        for chat in self.chats:
            if reference in (f"@{chat.username}", chat.username, chat.id):
                return chat
        raise ValueError("Cannot find any entity")

    async def get_messages(self, entity, *, limit, offset_id=0):
        self._maybe_fail()
        found = sorted(self.messages, key=lambda m: -m.id)
        if offset_id:
            found = [m for m in found if m.id < offset_id]
        page = TotalList(found[:limit])
        page.total = len(self.messages)
        return page

    async def delete_messages(self, entity, ids, revoke=True):
        self._maybe_fail()
        assert revoke
        assert len(ids) <= 100
        if self.undeletable & set(ids):
            raise MessageDeleteForbiddenError(None)
        self.batches.append(list(ids))
        self.messages = [m for m in self.messages if m.id not in ids]

    async def send_message(self, chat_id, text):
        sent = message(max(self.ids, default=0) + 1)
        sent.text = text

        async def edit(new_text):
            sent.text = new_text

        sent.edit = edit
        self.messages.append(sent)
        self.sent.append(sent)
        return sent
