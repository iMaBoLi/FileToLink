# FileToLink

A minimal Telegram bot that stores incoming media on your server and replies with a public direct-download link.

## What it does

- Accepts documents, videos, audio, animations, photos, voice messages, video notes and stickers.
- Stores files on local disk and returns a direct HTTP download URL.
- Uses random, hard-to-guess download IDs.
- Serves downloads with the original filename.

## Requirements

- Python 3.10+
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- A server reachable from the internet. Configure HTTPS with a reverse proxy for public use.

## Setup

```bash
git clone https://github.com/iMaBoLi/FileToLink.git
cd FileToLink
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` and set `BOT_TOKEN` and `BASE_URL`. Then run:

```bash
set -a
source .env
set +a
python app.py
```

The HTTP server listens on `0.0.0.0:8000` by default. Put it behind Nginx or Caddy and enable HTTPS. `BASE_URL` must be the public address of that server.

## Configuration

| Variable | Default | Description |
|---|---|---|
| BOT_TOKEN | required | Token from BotFather |
| BASE_URL | required | Public base URL of the download server |
| HOST | 0.0.0.0 | HTTP bind address |
| PORT | 8000 | HTTP port |
| STORAGE_DIR | ./storage | Persistent directory for uploaded files |
| MAX_FILE_SIZE_MB | 20 | Maximum accepted file size |

## Important limitations

- With the standard Telegram Bot API, bots can download files up to 20 MB. For larger files, run a self-hosted Telegram Local Bot API Server and adjust the implementation/configuration accordingly.
- The server must have a public address for links to work outside Telegram. A local computer address or localhost will not work.
- Anyone who has a link can download that file. Do not upload sensitive files.
- This first version does not automatically delete files. Monitor disk usage and back up persistent storage.
- Run only behind HTTPS in production.
