# BotOnlyFansDownloader

Downloader OnlyFans (chat) con bot Telegram per scaricare e inviare video in chat.

| Cartella | Descrizione |
|----------|-------------|
| [of_chat_downloader/](of_chat_downloader/) | CLI OnlyFans (`of-dl`) |
| [of_telegram_bot/](of_telegram_bot/) | Bot Telegram wrapper |

## Installazione su VPS (Linux)

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip ffmpeg

git clone https://github.com/Francy05/BotOnlyFansDownloader.git
cd BotOnlyFansDownloader

# Core OnlyFans
cd of_chat_downloader
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
deactivate

# Bot Telegram
cd ../of_telegram_bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data
cp bot.example.json data/bot.json
nano data/bot.json   # token, allowed_user_ids, local_api_url (opzionale)

# Avvio (in screen/tmux o systemd)
python main.py
```

Per video fino a 2 GB, avvia anche il server Bot API locale (Docker) — vedi [of_telegram_bot/README.md](of_telegram_bot/README.md).

DRM Widevine: copia i file CDM in `of_chat_downloader/drm_device/` e `mp4decrypt` per Linux.

## Setup su Windows

```powershell
git clone https://github.com/Francy05/BotOnlyFansDownloader.git
cd BotOnlyFansDownloader\of_chat_downloader
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe main.py login
```

```powershell
cd ..\of_telegram_bot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item bot.example.json data\bot.json
notepad data\bot.json
.\.venv\Scripts\python.exe main.py
```

Vedi [of_telegram_bot/README.md](of_telegram_bot/README.md).

## File locali (non nel repo)

- `auth.json` — cookie e token (creare con `login` su ogni PC)
- `downloads/` — file scaricati
- `drm_device/` — chiavi Widevine (solo OF)

Vedi `auth.json.example` in ogni sottoprogetto.

## Disclaimer

Uso personale. Rispetta i termini di servizio delle piattaforme e le leggi locali.
