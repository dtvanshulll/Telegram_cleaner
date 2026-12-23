"""Command mode: control the cleaner by sending messages from your own Telegram account."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

from telethon import events
from telethon.errors import RPCError

from .cleaner import CleanerError, Filters, Plan, Progress, TelegramCleaner, describe_chat
from .console import print_info, print_plain, print_warning

CONFIRM_SECONDS = 60
UPDATE_SECONDS = 3
COMMANDS = {"/deleteall", "/delete", "/status", "/pause", "/resume", "/stop", "/help"}
HELP = (
    "/deleteall - delete everything in this chat\n"
    "/deleteall @channel - delete everything over there\n"
    "/delete 500 - delete the newest 500 messages here\n"
    "/status - how it's going\n"
    "/pause, /resume, /stop - what they say\n\n"
    "Nothing is deleted until you answer yes."
)


@dataclass(slots=True)
class Pending:
    plan: Plan
    chat_id: int
    asked_at: float
    control_ids: list[int]  # our own command chatter, tidied up afterwards


class RemoteControl:
    def __init__(self, cleaner: TelegramCleaner) -> None:
        self.cleaner = cleaner
        self.client = cleaner.client
        self.saved_messages_id: int | None = None
        self.pending: Pending | None = None
        self.current: Pending | None = None
        self.task: asyncio.Task[None] | None = None

    async def listen(self) -> None:
        self.saved_messages_id = (await self.client.get_me()).id
        self.client.add_event_handler(self.on_message, events.NewMessage(outgoing=True))
        print_info("\nListening. Leave this window open and send /help to Saved Messages in Telegram.")
        print_plain("Press Ctrl+C here to quit.")
        await self.client.run_until_disconnected()

    async def on_message(self, event: Any) -> None:
        text = (event.raw_text or "").strip()
        if self.pending is not None and event.chat_id == self.pending.chat_id:
            if text.lower() == "yes":
                await self._confirmed(event)
                return
            if text.lower() == "no":
                self.pending = None
                await self._say(event.chat_id, "Cancelled. Nothing was deleted.")
                return

        command, _, argument = text.partition(" ")
        argument = argument.strip()
        command = command.lower()
        if command not in COMMANDS or not await self._is_for_us(event, command):
            return
        try:
            match command:
                case "/help":
                    await self._say(event.chat_id, HELP)
                case "/status" | "/pause" | "/resume" | "/stop":
                    text = self._status() if command == "/status" else self._control(command)
                    reply = await self._say(event.chat_id, text)
                    if self.current is not None and self.current.chat_id == event.chat_id:
                        self.current.control_ids += [event.id, reply.id]
                case "/deleteall":
                    await self._ask(event, Filters(), argument)
                case "/delete":
                    if argument.isascii() and argument.isdigit() and int(argument) > 0:
                        await self._ask(event, Filters(limit=int(argument)), "")
                    else:
                        await self._say(event.chat_id, "Say how many, like /delete 500")
        except (CleanerError, RPCError) as error:
            await self._say(event.chat_id, f"That didn't work: {error}")

    async def _is_for_us(self, event: Any, command: str) -> bool:
        """Bots have a /help and a /stop too, so don't answer when those are meant for them."""
        if event.chat_id == self.saved_messages_id:
            return True
        if getattr(await event.get_chat(), "bot", False):
            return False
        return command in {"/deleteall", "/delete"} or (self.busy and command != "/help")

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    async def _ask(self, event: Any, filters: Filters, target: str) -> None:
        if self.busy:
            await self._say(event.chat_id, "Already busy. Send /status or /stop")
            return

        self.pending = None
        chat = await self.cleaner.find_chat(target) if target else describe_chat(await event.get_chat())
        # Only what was there before the command counts, so "/delete 1" never eats the command itself.
        up_to = event.id - 1 if not target else None
        if up_to == 0:
            await self._say(event.chat_id, "Nothing to delete here.")
            return
        plan = await self.cleaner.plan(chat, filters, up_to=up_to)
        if plan.count == 0:
            await self._say(event.chat_id, f"Nothing to delete in {chat}.")
            return

        question = await self._say(
            event.chat_id,
            f"⚠️ {plan.count:,} messages will be deleted from {chat}, for everyone. There is no undo.\n"
            f"Send yes within {CONFIRM_SECONDS} seconds, or no to cancel.",
        )
        self.pending = Pending(plan, event.chat_id, time.monotonic(), [event.id, question.id])

    async def _confirmed(self, event: Any) -> None:
        pending, self.pending = self.pending, None
        assert pending is not None
        if time.monotonic() - pending.asked_at > CONFIRM_SECONDS:
            await self._say(event.chat_id, "Too slow, that question expired. Send the command again.")
            return
        if self.busy:
            await self._say(event.chat_id, "Already busy. Send /status or /stop")
            return
        pending.control_ids.append(event.id)
        self.current = pending
        self.task = asyncio.create_task(self._clean(pending))

    async def _clean(self, pending: Pending) -> None:
        message = await self._say(pending.chat_id, "Starting...")
        updates: asyncio.Queue[None] = asyncio.Queue(maxsize=1)

        def notify(_: Progress) -> None:
            if updates.empty():
                updates.put_nowait(None)

        async def show_progress() -> None:
            while True:
                await updates.get()
                await self._edit(message, self._status())
                await asyncio.sleep(UPDATE_SECONDS)

        reporter = asyncio.create_task(show_progress())
        try:
            result = await self.cleaner.run(pending.plan, notify)
            text = f"{'Stopped' if result.stopped else 'Done'}. {result.deleted:,} deleted."
            if result.failed:
                text += f" Telegram refused {result.failed:,}."
        except (CleanerError, RPCError, OSError) as error:
            text = f"That didn't work: {error}"
        finally:
            reporter.cancel()
            self.cleaner.paused = self.cleaner.stop_requested = False

        print_plain(f"{pending.plan.chat}: {text}")
        await self._edit(message, text)
        try:
            await self.client.delete_messages(pending.chat_id, pending.control_ids)
        except (RPCError, OSError) as error:
            print_warning(f"Couldn't tidy up the command messages: {error}")
        self.current = None

    def _status(self) -> str:
        if not self.busy:
            return "Doing nothing. Send /help for the commands."
        state = "Paused" if self.cleaner.paused else "Deleting"
        progress = self.cleaner.progress
        text = f"{state}: {progress.deleted:,} of {progress.total:,} deleted"
        return f"{text}, {progress.failed:,} refused" if progress.failed else text

    def _control(self, action: str) -> str:
        if not self.busy:
            return "Nothing is running."
        if action == "/stop":
            self.cleaner.stop_requested = True
            return "Stopping."
        self.cleaner.paused = action == "/pause"
        return "Paused. Send /resume to go on." if self.cleaner.paused else "Going on."

    async def _say(self, chat_id: int, text: str) -> Any:
        return await self.client.send_message(chat_id, text)

    async def _edit(self, message: Any, text: str) -> None:
        try:
            await message.edit(text)
        except (RPCError, OSError) as error:
            print_warning(f"Couldn't update the progress message: {error}")
