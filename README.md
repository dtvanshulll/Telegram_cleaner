<div align="center">

<img src="https://raw.githubusercontent.com/dtvanshulll/Telegram_cleaner/main/.github/assets/banner.svg" alt="TelegramCleaner: clean Telegram channels from the command line" width="100%">

**Delete Telegram channel messages in bulk — safely, from your own account.**

[![CI](https://github.com/dtvanshulll/Telegram_cleaner/actions/workflows/ci.yml/badge.svg)](https://github.com/dtvanshulll/Telegram_cleaner/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dtvanshul-telegram-cleaner)](https://pypi.org/project/dtvanshul-telegram-cleaner/)
[![Python](https://img.shields.io/pypi/pyversions/dtvanshul-telegram-cleaner)](https://pypi.org/project/dtvanshul-telegram-cleaner/)
[![License](https://img.shields.io/pypi/l/dtvanshul-telegram-cleaner)](LICENSE)

</div>

---

TelegramCleaner is a command-line tool that deletes messages from Telegram channels and groups you administer, using your own account (a userbot). It runs on top of [TeleBridge](https://github.com/dtvanshulll/telebridge), which handles rate limits, FloodWait retries, and the Telegram connection for it.

You can wipe a channel, delete the last N messages, filter by date or media type — and control everything either from the terminal or by sending commands to your own account inside Telegram.

> **Status: beta (v0.2.0).** The deletion core is tested and used in production by the author, but the CLI surface can still change before 1.0.

## Quick start

```bash
pip install dtvanshul-telegram-cleaner
telegramcleaner --version
```

The first run starts a setup wizard that asks for your [API ID and API hash](https://my.telegram.org), saves them to `.env`, and logs in your account once. After that, your session is reused automatically.

```bash
# See the channels and groups you administer
telegramcleaner list

# Delete ALL messages in a channel (asks for confirmation first)
telegramcleaner deleteall @mychannel

# Delete the last 1000 messages
telegramcleaner delete 1000 @mychannel
```

## Delete safely

This tool deletes real messages and cannot undo them. It gives you three safety nets — use them:

**1. Preview with `--dry-run`** — shows exactly what would be deleted, touches nothing:

```bash
telegramcleaner deleteall @mychannel --dry-run
```

**2. Filter before you wipe** — narrow what gets deleted instead of taking everything:

```bash
# Only messages from 2023
telegramcleaner deleteall @mychannel --after 2023-01-01 --before 2024-01-01

# Only media (photos, videos, files), never pinned messages
telegramcleaner deleteall @mychannel --media-only --skip-pinned

# Only messages you sent yourself
telegramcleaner deleteall @mychannel --own-only
```

**3. Confirmation everywhere** — `deleteall` asks `y/n` in the terminal, and in command mode a full wipe requires you to reply `yes` in Telegram before anything happens.

## Command mode

Control the cleaner from inside Telegram — useful on your phone:

```bash
telegramcleaner command-mode
```

Then send these to any chat, from your own account:

| Command | Alias | What it does |
|---|---|---|
| `deleteall` | `da` | Delete all messages in this chat (asks `yes`/`no` first) |
| `delete 500` | `d 500` | Delete the last 500 messages in this chat |
| `clean @channel` | `c @channel` | Delete all messages in another channel (also confirmed) |
| `status` | `s` | Live progress: state, deleted/failed counts, percent |
| `pause` / `resume` | `p` / `r` | Pause or resume the running cleanup |
| `stop` | `x` | Stop after the current batch |
| `help` | `h` | List the commands |

While a cleanup runs, the bot edits a live progress message in the chat every few seconds, and the terminal shows the same progress bar. The command and progress messages themselves are protected from deletion.

## How it works

- Messages are fetched oldest-first and deleted in batches of 100, so huge channels don't blow up memory.
- If a batch delete fails, it falls back to deleting messages one by one and counts the failures.
- Telegram's FloodWait responses are honoured automatically — the tool waits and retries instead of hammering the API.
- Pause/resume/stop are checked between every batch, so controls respond quickly without interrupting a delete call mid-flight.

## First run

You will be asked for:

- **Telegram API ID** and **API hash** — free, from [my.telegram.org](https://my.telegram.org)
- **Session name** — just a label for the login file (default: `telegramcleaner`)

Credentials are stored in `.env` in the working directory. Keep that file private; it is excluded by `.gitignore`.

## What TelegramCleaner does not do

- It does not delete other people's messages unless you are an admin with delete rights — Telegram enforces that, not the tool.
- It does not ban, mute, or moderate users. It only deletes messages.
- It is not for mass-DMing or spam. Bulk-deleting in channels you do not administer violates [Telegram's ToS](https://telegram.org/tos) and can get your account restricted.

## Project status

- **v0.2.0 (current):** dry-run, date-range and media/pinned/own filters, deleteall confirmation in command mode, `--version` flag, test suite and CI
- **Planned:** export-before-delete (save messages to JSON before removing them), scheduled cleanups

See [CHANGELOG.md](CHANGELOG.md) for details. Bug reports and pull requests are welcome.

## Links

- [PyPI: dtvanshul-telegram-cleaner](https://pypi.org/project/dtvanshul-telegram-cleaner/)
- [Issue tracker](https://github.com/dtvanshulll/Telegram_cleaner/issues)
- [TeleBridge — the framework underneath](https://github.com/dtvanshulll/telebridge)

## License

MIT — see [LICENSE](LICENSE).

## Author

Anshul Dubey · [GitHub](https://github.com/dtvanshulll) · [Telegram](https://t.me/dtvanshul)
