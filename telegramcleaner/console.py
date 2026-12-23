from __future__ import annotations

import signal
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from getpass import getpass

from colorama import Fore, Style, just_fix_windows_console


def initialize_console() -> None:
    just_fix_windows_console()
    # Channel names can hold any emoji; a console that can't draw one must not crash us.
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="replace")


def print_plain(message: str = "") -> None:
    print(message)


def print_info(message: str) -> None:
    print(f"{Fore.CYAN}{message}{Style.RESET_ALL}")


def print_success(message: str) -> None:
    print(f"{Fore.GREEN}{message}{Style.RESET_ALL}")


def print_warning(message: str) -> None:
    print(f"{Fore.YELLOW}{message}{Style.RESET_ALL}")


def print_error(message: str) -> None:
    print(f"{Fore.RED}{message}{Style.RESET_ALL}")


def print_header(message: str) -> None:
    print(f"\n{Style.BRIGHT}{Fore.BLUE}{message}{Style.RESET_ALL}")


def prompt_text(message: str) -> str:
    with _ctrl_c_works():
        return input(f"{Style.BRIGHT}{Fore.MAGENTA}{message}{Style.RESET_ALL}").strip()


def prompt_password(message: str) -> str:
    with _ctrl_c_works():
        return getpass(message)


@contextmanager
def _ctrl_c_works() -> Iterator[None]:
    """asyncio only notes the first Ctrl+C and lets input() go on waiting, so bypass it here."""
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous)
