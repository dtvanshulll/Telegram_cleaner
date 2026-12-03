# Changelog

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
