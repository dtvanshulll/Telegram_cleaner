from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import sqlite3
import sys
import traceback
from datetime import datetime

from telethon.errors import FloodWaitError, RPCError

from . import __version__
from .cleaner import CleanerError, Filters, TelegramCleaner
from .config import app_dir
from .console import initialize_console, print_error, print_header, print_warning, prompt_text
from .menu import clean, parse_day, run_menu
from .remote import RemoteControl
from .wizard import log_in


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="telegramcleaner",
        description="Deletes messages from your Telegram channels and groups. "
        "Run it without any options to get a menu.",
    )
    parser.add_argument("--version", action="version", version=f"telegramcleaner {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command")

    filters = argparse.ArgumentParser(add_help=False)
    filters.add_argument("--dry-run", action="store_true", help="count only, delete nothing")
    filters.add_argument("--after", type=_day, metavar="YYYY-MM-DD", help="only from this day on")
    filters.add_argument("--before", type=_day, metavar="YYYY-MM-DD", help="only before this day")
    filters.add_argument("--media-only", action="store_true", help="only photos, videos and files")
    filters.add_argument("--skip-pinned", action="store_true", help="keep pinned messages")
    filters.add_argument("--own-only", action="store_true", help="only messages you sent")

    delete_all = commands.add_parser(
        "deleteall", aliases=["clean"], parents=[filters], help="delete everything in a chat"
    )
    delete_all.add_argument("channel", help="@name, link or ID")
    delete_all.set_defaults(command="deleteall", count=None)

    delete = commands.add_parser("delete", parents=[filters], help="delete the newest messages in a chat")
    delete.add_argument("count", type=_count, help="how many")
    delete.add_argument("channel", help="@name, link or ID")
    delete.set_defaults(command="delete")

    commands.add_parser("list", help="the menu, same as running it without options")
    commands.add_parser("command-mode", help="control it by sending messages in Telegram")
    return parser


def _day(raw_value: str) -> datetime:
    try:
        return parse_day(raw_value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"'{raw_value}' isn't a date like 2024-01-31") from error


def _count(raw_value: str) -> int:
    if raw_value.isascii() and raw_value.isdigit() and int(raw_value) > 0:
        return int(raw_value)
    raise argparse.ArgumentTypeError(f"'{raw_value}' isn't a number above zero")


async def run(args: argparse.Namespace) -> int:
    client = await log_in()
    cleaner = TelegramCleaner(client, on_wait=_say_waiting)
    try:
        if args.command == "command-mode":
            await RemoteControl(cleaner).listen()
            return 0
        if args.command in {"deleteall", "delete"}:
            filters = Filters(
                limit=args.count,
                before=args.before,
                after=args.after,
                media_only=args.media_only,
                skip_pinned=args.skip_pinned,
                own_only=args.own_only,
            )
            chat = await cleaner.find_chat(args.channel)
            return await clean(cleaner, chat, filters, dry_run=args.dry_run)
        return await run_menu(cleaner)
    finally:
        await client.disconnect()


def _say_waiting(seconds: int) -> None:
    print_warning(f"\nTelegram says slow down. Waiting {seconds} seconds, then going on by itself.")


def main() -> int:
    os.umask(0o077)  # the login file gives full access to the account, so keep it private
    logging.basicConfig(level=logging.CRITICAL)
    initialize_console()
    args = build_parser().parse_args()
    if args.command is None:
        print_header(f"TelegramCleaner {__version__}")

    try:
        return asyncio.run(run(args))
    except (OSError, asyncio.IncompleteReadError) as error:  # the second one is an EOFError too
        print_error(f"Can't reach Telegram. Is your internet on, and is Telegram allowed on it? ({error})")
    except (KeyboardInterrupt, EOFError):
        print_warning("\nStopped. Whatever is already deleted stays deleted.")
        return 130
    except CleanerError as error:
        print_error(str(error))
    except FloodWaitError as error:
        print_error(f"Too many tries. Telegram wants you to wait {error.seconds // 60 + 1} minutes.")
    except RPCError as error:
        print_error(f"Telegram said no: {error}")
    except sqlite3.OperationalError:
        print_error("It's already running in another window. Close that one first.")
    except Exception:
        log_path = app_dir() / "error.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(traceback.format_exc(), encoding="utf-8")
        print_error(f"Something broke, and it's not your fault. Details are in {log_path}")
        print_error("Please report it: https://github.com/dtvanshulll/Telegram_cleaner/issues")
    finally:
        # Double-clicked on Windows: without this the window vanishes before anyone can read it.
        if getattr(sys, "frozen", False) and len(sys.argv) == 1:
            _wait_for_enter()
    return 1


def _wait_for_enter() -> None:
    with contextlib.suppress(KeyboardInterrupt, EOFError):
        prompt_text("\nPress Enter to close. ")
