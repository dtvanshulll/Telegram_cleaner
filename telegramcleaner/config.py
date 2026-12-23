from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

ENV_FILE = ".env"
DEFAULT_SESSION_NAME = "telegramcleaner"


@dataclass(frozen=True, slots=True)
class CleanerConfig:
    api_id: int
    api_hash: str
    session_path: Path


def app_dir() -> Path:
    return Path.home() / ".telegramcleaner"


def load_config() -> CleanerConfig | None:
    """Return the saved settings, or None when setup hasn't been done yet.

    Versions before 0.3.0 kept their files in the current folder, so that is checked first.
    """
    for folder in (Path.cwd(), app_dir()):
        config = _read_config(folder)
        if config is not None:
            return config
    return None


def save_config(api_id: int, api_hash: str) -> CleanerConfig:
    folder = app_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    env_path = folder / ENV_FILE
    env_path.unlink(missing_ok=True)
    descriptor = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(
            f"TELEGRAM_API_ID={api_id}\nTELEGRAM_API_HASH={api_hash}\nSESSION_NAME={DEFAULT_SESSION_NAME}\n"
        )
    return CleanerConfig(api_id, api_hash, folder / DEFAULT_SESSION_NAME)


def forget_config() -> None:
    (app_dir() / ENV_FILE).unlink(missing_ok=True)


def parse_api_id(raw_value: str) -> int | None:
    value = raw_value.strip()
    return int(value) if value.isascii() and value.isdigit() and int(value) > 0 else None


def parse_api_hash(raw_value: str) -> str | None:
    value = raw_value.strip().lower()
    is_hash = len(value) == 32 and all(character in "0123456789abcdef" for character in value)
    return value if is_hash else None


def _read_config(folder: Path) -> CleanerConfig | None:
    env_path = folder / ENV_FILE
    if not env_path.is_file():
        return None
    values = dotenv_values(env_path)
    api_id = parse_api_id(values.get("TELEGRAM_API_ID") or "")
    api_hash = parse_api_hash(values.get("TELEGRAM_API_HASH") or "")
    if api_id is None or api_hash is None:
        return None
    session_name = (values.get("SESSION_NAME") or "").strip() or DEFAULT_SESSION_NAME
    return CleanerConfig(api_id, api_hash, folder / session_name)
