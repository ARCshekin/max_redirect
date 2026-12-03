# MAX → Telegram Relay

A small Python bot that forwards new messages and attachments from a MAX chat to Telegram.

## Features

- Reads recent MAX messages through a WebSocket connection
- Preserves basic message formatting
- Forwards text, photos, and files to Telegram
- Avoids duplicate delivery during a running session

## Requirements

- Python 3.10+
- A Telegram bot token and destination chat ID
- A MAX account token and source chat ID

## Setup

```bash
git clone https://github.com/ARCshekin/max_redirect.git
cd max_redirect
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Open `bot.py` and replace the four placeholder values in the configuration section:

- `TOKEN` — MAX session token
- `CHAT_ID` — MAX source chat ID
- `TG_BOT_TOKEN` — Telegram bot token
- `TG_CHAT_ID` — Telegram destination chat ID

Then run:

```bash
python3 bot.py
```

## Security

Never commit real tokens. Treat the MAX session token like a password, use a dedicated account where possible, and revoke credentials immediately if they are exposed. This project uses an unofficial MAX WebSocket interface, so compatibility can change without notice.

## Status

Experimental personal utility. Review the code and platform terms before production use.
