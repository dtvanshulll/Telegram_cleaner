# Changelog

## 0.3.0

### Added
- A menu: start it without options, pick a channel by number, pick what goes
- The list shows every channel and group you own, then every one where you're an admin
- `TelegramCleaner.exe` for Windows, and a one-line installer for Termux, macOS and Linux
- Log out from the menu
- `python -m telegramcleaner`

### Changed
- Every delete shows the count first and waits for `DELETE` (or `yes` in Telegram)
- Telegram commands are full names with a slash, like `/deleteall`. One-letter shortcuts are gone everywhere
- Keys and login live in `~/.telegramcleaner`. A `.env` from an older version still works in its own folder
- Dates follow your device's clock instead of UTC
- Messages go newest first

### Fixed
- Installing from the repo failed, because it needed a version of a dependency that was never published
- `delete N` deleted without asking
- Sending `deleteall` twice in Telegram counted as a yes
- Commands posted in a channel were ignored
- `--media-only` also took text messages with a link preview
- Channel IDs like `-100123456789` were read as phone numbers

### Removed
- TeleBridge. It uses Telethon directly now
- `channels.json`, the example script and the importable Python functions behind them
- The log file. If it crashes, the details go to `~/.telegramcleaner/error.log`

## 0.2.0

### Added
- `--dry-run` flag: preview exactly what would be deleted without touching anything
- Date-range filters: `--before YYYY-MM-DD` and `--after YYYY-MM-DD` (UTC)
- Message filters: `--media-only`, `--skip-pinned`, `--own-only`
- `telegramcleaner --version` flag
- Command-mode safety: `deleteall`/`da` and `clean`/`c` now require an explicit
  `yes` reply in Telegram within 60 seconds before a full wipe starts
- Test suite (16 tests) covering config parsing, command parsing, filters,
  dry-run, the confirmation flow, and cleanup runs
- GitHub Actions CI: ruff, mypy, pytest (3.10-3.12) with coverage, build check
- `telebridge` dependency pinned to `>=0.2.0`

### Changed
- Package version is now read dynamically from `telegramcleaner.__version__`
- Filtered deletions stream oldest-first with an indeterminate progress bar
  (the exact total is unknown when filters are active)
- Progress bar shows "Would delete" in dry-run mode

## 0.1.1

- Packaging fixes for PyPI release

## 0.1.0

- Initial release: CLI (`deleteall`, `delete N`, `clean`, `list`, `command-mode`),
  setup wizard, in-Telegram command control, live progress messages,
  pause/resume/stop, batch deletion with per-message fallback, FloodWait handling
