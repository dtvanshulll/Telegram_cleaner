<img src="https://raw.githubusercontent.com/dtvanshulll/Telegram_cleaner/main/.github/assets/banner.svg" alt="TelegramCleaner. Your channel has a past. It doesn't need one." width="100%">

Deletes messages from your Telegram channels and groups. All of them, or just the ones you regret.

Good for selling a channel, starting over, or pretending 2021 never happened. No judgment. Some judgment.

<p align="center"><img src="https://raw.githubusercontent.com/dtvanshulll/Telegram_cleaner/main/.github/assets/demo.svg" alt="Pick a channel, pick what goes, type DELETE, done." width="680"></p>

## Get it

**Windows**

[**Download TelegramCleaner.exe**](https://github.com/dtvanshulll/Telegram_cleaner/releases/latest/download/TelegramCleaner.exe) and double-click it.

Windows will act like you downloaded a bomb. That's because I didn't pay for a certificate. Click **More info**, then **Run anyway**.

**Android**

Get [Termux from F-Droid](https://f-droid.org/packages/com.termux/), open it, paste this:

```bash
curl -fsSL https://raw.githubusercontent.com/dtvanshulll/Telegram_cleaner/main/install.sh | sh
```

Then type `telegramcleaner`. Congrats, you're a hacker now.

**Mac and Linux**

Same line as Android, in your terminal. You'll need [Python](https://www.python.org/downloads/) 3.10 or newer.

## The first time

1. **Get your keys.** Log in at [my.telegram.org](https://my.telegram.org), click **API development tools**, fill in any name, save. Copy the two values into the app. It's free, just ugly.
2. **Log in.** Type your phone number. The code comes to your Telegram app, not by SMS.
3. **Pick a channel.** You'll see every one you own, then every one where you're an admin. Type its number.

You do 1 and 2 once. After that it's just the list.

## Will it ruin my life?

Only if you ask it to. Twice.

- It counts first and shows you the number. Nothing goes until you type `DELETE`.
- **There is no undo.** Telegram doesn't have a trash can. Neither do I.
- Your keys and login stay on your device, in a folder called `.telegramcleaner`. **Never send that folder to anyone**, it's basically your account.
- Done with it? Pick **L** in the menu and it logs out and forgets you.

## From inside Telegram

Pick **T** in the menu, leave the app open, and send these from your own account:

| Send this | What happens |
|---|---|
| `/deleteall` | Everything in this chat goes |
| `/deleteall @channel` | Everything over there goes |
| `/delete 500` | The newest 500 here go |
| `/status` `/pause` `/resume` `/stop` | You can guess |
| `/help` | This list, in Saved Messages |

It asks first. You have a minute to say `yes`.

Don't want subscribers watching you type? Use `/deleteall @channel` from Saved Messages.

## For people who like typing

```bash
telegramcleaner deleteall @channel --dry-run              # just count
telegramcleaner delete 500 @channel                       # newest 500
telegramcleaner deleteall @channel --after 2023-01-01 --before 2024-01-01
telegramcleaner deleteall @channel --media-only --skip-pinned
telegramcleaner deleteall @group --own-only               # only what you sent
```

## It's not working

- **"Can't clean, no 'Delete messages' right."** Ask the owner to switch that on for you. Bring snacks.
- **It says it's waiting.** Telegram told it to slow down. It goes on by itself, so leave it open.
- **One message won't die.** That's Telegram's "channel created" notice. It outlives us all.
- **Something else?** [Tell me](https://github.com/dtvanshulll/Telegram_cleaner/issues).

MIT license. Made by [Anshul](https://github.com/dtvanshulll). What you delete with it is on you.
