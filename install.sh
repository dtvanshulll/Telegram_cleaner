#!/bin/sh
# Installs TelegramCleaner on Termux, macOS and Linux. Run it again to update.
set -eu

SOURCE="${TELEGRAMCLEANER_SOURCE:-https://github.com/dtvanshulll/Telegram_cleaner/archive/refs/heads/main.zip}"
APP="$HOME/.telegramcleaner"

say() { printf '\n%s\n' "$1"; }
fail() { say "$1"; exit 1; }

case "${PREFIX:-}" in
  *com.termux*)
    BIN="$PREFIX/bin"
    if ! command -v python3 >/dev/null; then
      say "Installing Python first. This takes a minute."
      # stdin is this script when piped from curl, so don't let pkg read it
      pkg install -y --no-install-recommends python python-ensurepip-wheels </dev/null
    fi
    ;;
  *)
    BIN="$HOME/.local/bin"
    ;;
esac

python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null ||
  fail "You need Python 3.10 or newer. Get it from https://www.python.org/downloads/ and run this again."

say "Installing TelegramCleaner..."
mkdir -p "$APP" "$BIN"
chmod 700 "$APP"
python3 -m venv --clear "$APP/app" ||
  fail "Python is missing its venv part. On Ubuntu or Debian: sudo apt install python3-venv, then run this again."
"$APP/app/bin/python" -m pip install --quiet --disable-pip-version-check "$SOURCE"
ln -sf "$APP/app/bin/telegramcleaner" "$BIN/telegramcleaner"

case ":$PATH:" in
  *":$BIN:"*) say "Done. Now type: telegramcleaner" ;;
  *) say "Done. Now type: $BIN/telegramcleaner" ;;
esac
