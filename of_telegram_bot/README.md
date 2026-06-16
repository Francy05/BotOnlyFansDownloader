# OF Telegram Bot

Bot [Telegram](https://core.telegram.org/bots/api) che controlla **OF Chat Downloader** senza modificare il codice del programma principale.

## Cosa fa

- Menu con pulsanti inline
- **Login OnlyFans** guidato in chat (incolli cookie/header dal browser)
- Imposta quante chat processare (5, 6, 7… fino a 50) — ordinate per **ultimo messaggio**
- **Avvia download**: una chat alla volta, **un video alla volta**
- Riutilizza lo skip dei video già scaricati (`download_state.json`)
- Invia ogni video scaricato **direttamente in chat Telegram** (qualità source / DRM come da OF)

## Requisiti

- Python 3.10+
- `of_chat_downloader` configurato (auth, DRM in `drm_device/` se serve)
- Token bot da [@BotFather](https://t.me/BotFather)
- Il bot gira su un PC/server dove gira già OF Chat Downloader

## Installazione

```bash
cd of_telegram_bot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Configurazione

### File persistente (consigliato)

Copia il template e compila i tuoi dati:

```powershell
cd of_telegram_bot
Copy-Item bot.example.json data\bot.json
notepad data\bot.json
```

Su Linux/VPS:

```bash
mkdir -p data
cp bot.example.json data/bot.json
nano data/bot.json
```

Oppure avvia `python main.py` una volta: crea automaticamente `data/bot.json` dal template.

Contenuto di `data/bot.json`:

```json
{
  "bot_token": "123456789:ABC...",
  "allowed_user_ids": [648320503],
  "local_api_url": ""
}
```

- **bot_token** — da [@BotFather](https://t.me/BotFather)
- **allowed_user_ids** — lista dei tuoi ID Telegram (solo questi possono usare il bot)
- **local_api_url** — lascia vuoto per l'API cloud (~49 MB). Per video fino a 2 GB vedi sotto.

Il file `data/bot.json` **non va committato** (è in `.gitignore`).

Per trovare il tuo user ID: scrivi a [@userinfobot](https://t.me/userinfobot).

### Variabili d'ambiente (opzionale)

Le env hanno **priorità** sul file, utili per override temporanei:

```powershell
$env:TELEGRAM_BOT_TOKEN = "123456:ABC..."
$env:TELEGRAM_ALLOWED_USER_IDS = "648320503"
$env:TELEGRAM_LOCAL_API_URL = "http://localhost:8081"
```

Il bot usa gli stessi file di `of_chat_downloader`:

- `../of_chat_downloader/auth.json`
- `../of_chat_downloader/drm_device/`
- `../of_chat_downloader/downloads/`

## Avvio

```bash
.\.venv\Scripts\python.exe main.py
```

Poi apri il bot su Telegram e invia `/start`.

## Login da telefono

OnlyFans richiede cookie dal browser. Dal telefono puoi:

1. Recuperare i valori su PC e incollarli nel bot, oppure
2. Usare un browser mobile con strumenti dev / proxy HTTP

Nel menu: **Come fare login da telefono** per la guida completa.

## Video grandi (> 49 MB)

Telegram cloud accetta upload fino a **~49 MB**. Per un video da 150 MB hai due opzioni:

### Opzione A — Compressione automatica (default, già attiva)

Il bot corregge anche l'**aspect ratio** (video schiacciati/stretchati da metadata DASH)
e comprime con **ffmpeg** prima dell'invio se il file supera ~49 MB.

```powershell
# Default: true — non serve impostare nulla
$env:TELEGRAM_COMPRESS_LARGE_VIDEOS = "true"
```

L'originale resta in `downloads/` a qualità piena; in chat ricevi la versione `*_tg.mp4`.

### Opzione B — Qualità originale (Bot API locale, fino a 2 GB)

Per inviare file **senza compressione** (es. 150 MB, 500 MB, fino a ~2 GB) serve un
**server Bot API locale** ufficiale Telegram, che gira sulla tua macchina o su un VPS.

#### Perché serve

L'API cloud di Telegram (`api.telegram.org`) accetta upload fino a ~49 MB.
Il server locale bypassa questo limite e permette upload fino a **2000 MB**.

#### Prerequisiti

1. **api_id** e **api_hash** da [my.telegram.org](https://my.telegram.org/apps)  
   (Account → API development tools → crea un'app)
2. **Docker Desktop** (consigliato su Windows) oppure WSL2/Linux
3. Il bot Python deve poter raggiungere il server (es. `http://localhost:8081`)

#### Setup con Docker (Windows / Linux)

```powershell
# Sostituisci API_ID e API_HASH con i tuoi da my.telegram.org
docker run -d `
  --name telegram-bot-api `
  --restart unless-stopped `
  -p 8081:8081 `
  -v telegram-bot-api-data:/var/lib/telegram-bot-api `
  -e TELEGRAM_API_ID=12345678 `
  -e TELEGRAM_API_HASH=abcdef0123456789abcdef0123456789 `
  aiogram/telegram-bot-api:latest
```

Verifica che risponda:

```powershell
curl http://localhost:8081
```

#### Collegare il bot

In `data/bot.json`:

```json
{
  "bot_token": "...",
  "allowed_user_ids": [648320503],
  "local_api_url": "http://localhost:8081"
}
```

Oppure:

```powershell
$env:TELEGRAM_LOCAL_API_URL = "http://localhost:8081"
.\.venv\Scripts\python.exe main.py
```

All'avvio vedrai nel log: `Bot API locale attiva: http://localhost:8081 (upload fino a ~2 GB)`.

#### Server dedicato (VPS)

Se il bot gira su un PC e il server API su un altro:

1. Installa Docker sul VPS (Ubuntu consigliato)
2. Avvia lo stesso container con porta `8081` aperta **solo in rete locale/VPN**  
   (non esporre pubblicamente senza firewall)
3. In `bot.json` usa l'IP interno: `"local_api_url": "http://192.168.1.50:8081"`

Consiglio: bot e `telegram-bot-api` sulla **stessa macchina** o sulla stessa LAN privata.

#### Note importanti

- Il server locale deve restare **sempre acceso** mentre usi il bot
- Il primo avvio può richiedere qualche minuto (scarica dati TDLib)
- I file grandi impiegano più tempo per l'upload verso Telegram
- Con API locale il bot invia l'originale senza comprimere (se sotto 2 GB)
- Se il server locale non è raggiungibile, il bot non parte / non invia file

#### Alternative senza Docker

Su Linux/WSL puoi compilare [telegram-bot-api](https://github.com/tdlib/telegram-bot-api)
da sorgente e avviarlo con:

```bash
telegram-bot-api --api-id=API_ID --api-hash=API_HASH --local --http-port=8081
```

Su Windows nativo Docker è l'opzione più semplice.

## Sicurezza

- Imposta sempre `TELEGRAM_ALLOWED_USER_IDS` (solo il tuo account)
- Non committare il token né `auth.json`
- Uso personale; rispetta i ToS OnlyFans e le leggi locali
