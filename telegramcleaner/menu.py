"""The numbered menu people get when they start the app without any options."""

from __future__ import annotations

from datetime import datetime, timedelta

from tqdm import tqdm

from .cleaner import Chat, Filters, Plan, Progress, TelegramCleaner
from .console import (
    print_error,
    print_header,
    print_info,
    print_plain,
    print_success,
    print_warning,
    prompt_text,
)
from .remote import RemoteControl
from .wizard import log_out

CONFIRM_WORD = "DELETE"


async def run_menu(cleaner: TelegramCleaner) -> int:
    chats = await cleaner.my_chats()
    while True:
        _show_chats(chats)
        print_plain("\n  T. Control it from inside Telegram")
        print_plain("  L. Log out and forget me on this device")
        print_plain("  Q. Quit\n")

        choice = _choose("Which one? ", len(chats), {"t", "l", "q"})
        if choice == "q":
            return 0
        if choice == "t":
            await RemoteControl(cleaner).listen()
            return 0
        if choice == "l":
            await log_out(cleaner.client)
            return 0

        chat = chats[int(choice) - 1]
        if not chat.can_delete:
            print_warning(f"You can't clean {chat}. Ask its owner for the 'Delete messages' admin right.")
            continue
        filters = _ask_filters()
        if filters is not None:
            await clean(cleaner, chat, filters)
            prompt_text("\nPress Enter to go back to the list. ")


def _show_chats(chats: list[Chat]) -> None:
    if not chats:
        print_warning("\nYou don't own any channel or group, and you're not an admin in one either.")
    previous = None
    for number, chat in enumerate(chats, start=1):
        if chat.is_owner != previous:
            print_header("You own" if chat.is_owner else "You're an admin in")
            previous = chat.is_owner
        locked = "" if chat.can_delete else " - can't clean, no 'Delete messages' right"
        print_plain(f"  {number}. {chat}{locked}")


async def clean(cleaner: TelegramCleaner, chat: Chat, filters: Filters, *, dry_run: bool = False) -> int:
    """Count, show, ask, delete. Every deletion from the terminal goes through here."""
    print_info("\nCounting...")
    plan = await cleaner.plan(chat, filters, on_scan=_show_scan)
    if plan.count == 0:
        print_success(f"Nothing to delete in {chat}.")
        return 0

    print_warning(f"{plan.count:,} messages will be deleted from {chat}, for everyone.")
    if dry_run:
        print_info("This was a preview. Nothing was deleted.")
        return 0
    if not _confirm():
        print_info("Cancelled. Nothing was deleted.")
        return 1
    return await _delete(cleaner, plan)


async def _delete(cleaner: TelegramCleaner, plan: Plan) -> int:
    print_plain("Deleting. Press Ctrl+C to stop.")
    with tqdm(total=plan.count, unit="msg", dynamic_ncols=True) as bar:

        def show(progress: Progress) -> None:
            bar.update(progress.done - bar.n)

        result = await cleaner.run(plan, show)

    print_success(f"Done. {result.deleted:,} deleted.")
    if result.failed:
        print_error(f"Telegram refused to delete {result.failed:,}.")
    if result.left:
        print_info(
            f"{result.left:,} still there. New posts, or the 'created' notice that Telegram never lets go."
        )
    return 1 if result.failed else 0


def _confirm() -> bool:
    print_warning("There is no undo. Not even if you ask nicely.")
    return prompt_text(f"Type {CONFIRM_WORD} to go ahead, or just press Enter to cancel: ") == CONFIRM_WORD


def _show_scan(found: int) -> None:
    print(f"\r{found:,} found so far", end="\r", flush=True)


def _ask_filters() -> Filters | None:
    print_header("What should go?")
    print_plain("  1. Everything")
    print_plain("  2. The newest messages (you say how many)")
    print_plain("  3. Messages between two dates")
    print_plain("  4. Only photos, videos and files")
    print_plain("\n  B. Back\n")
    choice = _choose("Pick one: ", 4, {"b"})
    if choice == "b":
        return None

    limit = _ask_number("How many? ") if choice == "2" else None
    after = before = None
    if choice == "3":
        after = _ask_date("From which day? Like 2024-01-31, or Enter for the very beginning: ")
        last_day = _ask_date("Up to which day, included? Enter for today: ")
        before = next_day(last_day) if last_day else None
    keep_pinned = prompt_text("Keep pinned messages? (y/N): ").lower() in {"y", "yes"}
    return Filters(limit=limit, before=before, after=after, media_only=choice == "4", skip_pinned=keep_pinned)


def parse_day(raw_value: str) -> datetime:
    """Midnight at the start of that day, on this device's clock, like Telegram shows it."""
    return datetime.strptime(raw_value, "%Y-%m-%d").astimezone()


def next_day(day: datetime) -> datetime:
    return (day.replace(tzinfo=None) + timedelta(days=1)).astimezone()


def _choose(question: str, highest: int, letters: set[str]) -> str:
    while True:
        answer = prompt_text(question).lower()
        if answer in letters or (answer.isascii() and answer.isdigit() and 1 <= int(answer) <= highest):
            return answer
        print_warning("Type a number or letter from the list.")


def _ask_number(question: str) -> int:
    while True:
        answer = prompt_text(question)
        if answer.isascii() and answer.isdigit() and int(answer) > 0:
            return int(answer)
        print_warning("A number, please. Like 500.")


def _ask_date(question: str) -> datetime | None:
    while True:
        answer = prompt_text(question)
        if not answer:
            return None
        try:
            return parse_day(answer)
        except ValueError:
            print_warning("Write it like 2024-01-31: year, month, day.")
