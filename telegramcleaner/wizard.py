"""First-run setup: the API keys, then the Telegram login."""

from __future__ import annotations

from telethon import TelegramClient, utils
from telethon.errors import ApiIdInvalidError, PhoneNumberInvalidError

from .cleaner import CleanerError
from .config import CleanerConfig, forget_config, load_config, parse_api_hash, parse_api_id, save_config
from .console import (
    print_error,
    print_header,
    print_info,
    print_plain,
    print_success,
    print_warning,
    prompt_password,
    prompt_text,
)


def run_setup_wizard() -> CleanerConfig:
    print_header("First time here? Two minutes of setup, once.")
    print_plain("Telegram wants every app to have its own key. It's free:")
    print_plain("  1. Open https://my.telegram.org and log in with your phone number.")
    print_plain("  2. Click 'API development tools'.")
    print_plain("  3. Type any name you like in the form and save it.")
    print_plain("  4. Copy the two values it shows you into here.\n")

    while (api_id := parse_api_id(prompt_text("App api_id (a number): "))) is None:
        print_warning("That's not it. It's the short one, digits only.")
    while (api_hash := parse_api_hash(prompt_text("App api_hash (the long one): "))) is None:
        print_warning("That's not it. It's 32 letters and digits, so copy the whole thing.")

    config = save_config(api_id, api_hash)
    print_success("Saved on this device only. You won't be asked again.")
    return config


async def log_in() -> TelegramClient:
    """Return a client that is logged in, running whatever setup is still missing."""
    config = load_config() or run_setup_wizard()
    while True:
        client = TelegramClient(
            str(config.session_path),
            config.api_id,
            config.api_hash,
            flood_sleep_threshold=0,  # the cleaner waits itself, so it can say that it's waiting
        )
        try:
            print_plain("Connecting to Telegram...")
            await client.connect()
            if not await client.is_user_authorized():
                print_header("Log in to Telegram")
                print_plain("Your number with the country code, like +91 98765 43210.")
                print_plain("The code arrives inside your Telegram app, not by SMS.")
                await client.start(phone=_ask_phone, code_callback=_ask_code, password=_ask_password)
            me = await client.get_me()
        except ApiIdInvalidError:
            await client.disconnect()
            print_error("Telegram says those keys are wrong. Let's try again.")
            forget_config()
            config = run_setup_wizard()
        except PhoneNumberInvalidError:
            await client.disconnect()
            print_error("Telegram doesn't know that phone number. Let's try again.")
        except RuntimeError as error:  # Telethon's way of saying the code was wrong three times
            await client.disconnect()
            raise CleanerError("Wrong code three times. Start again to get a fresh one.") from error
        except BaseException:
            await client.disconnect()
            raise
        else:
            print_info(f"Logged in as {utils.get_display_name(me)}")
            return client


async def log_out(client: TelegramClient) -> None:
    await client.log_out()
    forget_config()
    print_success("Logged out. The login is gone from this device.")
    leftover = load_config()
    if leftover is not None:
        print_warning(f"Your API keys are still in the .env file in {leftover.session_path.parent}")


def _ask_phone() -> str:
    while True:
        phone = prompt_text("Phone number: ")
        if phone.startswith("+") and utils.parse_phone(phone):
            return phone
        print_warning("Start with + and your country code, like +91.")


def _ask_code() -> str:
    return prompt_text("Login code: ")


def _ask_password() -> str:
    print_plain("You have two-step verification on. Nothing shows while you type, that's normal.")
    return prompt_password("Your Telegram password: ")
