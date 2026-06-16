# OF Chat Downloader

CLI Python per scaricare foto, video, GIF e audio dalle **chat OnlyFans** a cui hai già accesso.

Backend basato su [UltimaScraperAPI](https://github.com/UltimaHoarder/UltimaScraperAPI) (solo OnlyFans): autenticazione, API, firma richieste e **Widevine DRM**.

## Disclaimer

- Richiede un account OnlyFans attivo e contenuti già acquistati o accessibili
- Rispetta i [Termini di servizio](https://onlyfans.com/terms) di OnlyFans
- Il download DRM richiede file Widevine CDM legittimi — l'utente è responsabile del rispetto delle leggi locali
- Solo per uso personale/educativo

## Requisiti

- Python 3.10+
- Account OnlyFans con abbonamenti attivi
- **ffmpeg** (per unire audio/video DRM) — incluso via `imageio-ffmpeg` o nel PATH
- **mp4decrypt** (Bento4) in `drm_device/` — solo per video Widevine

## Installazione

```bash
cd of_chat_downloader
pip install -r requirements.txt
pip install -e .
```

## Autenticazione

OnlyFans richiede cookie e header dal browser (nessun login email/password via API).

1. Accedi a [onlyfans.com](https://onlyfans.com)
2. DevTools (F12) → **Network** → filtra **XHR**
3. Ricarica e apri una richiesta `users/me` o `init`
4. Copia da **Request Headers**: `Cookie` (sess, auth_id), `User-Agent`, `x-bc`

```bash
of-dl login
```

Salva in `auth.json` (escluso da git).

## Configurazione DRM (Widevine)

Alcuni video (soprattutto PPV recenti) usano **Widevine DRM** (`files.drm` nel JSON API).

### File necessari

Metti in `drm_device/`:

| File | Descrizione |
|------|-------------|
| `device_client_id_blob` | Client ID blob Widevine CDM |
| `device_private_key` | Chiave privata dispositivo |
| `mp4decrypt` / `mp4decrypt.exe` | Bento4 mp4decrypt |

Verifica configurazione:

```bash
of-dl drm-status
```

Se i file CDM sono assenti, i video DRM vengono **saltati** (foto e video non-DRM funzionano comunque).

Riferimento implementazione: [UltimaScraperAPI — DRM](https://github.com/UltimaHoarder/UltimaScraperAPI).

## Utilizzo

### Menu interattivo

```bash
of-dl
```

### Comandi

```bash
of-dl chats                    # Lista chat
of-dl download --chat 1        # Scarica chat #1
of-dl download --chat 1 --type video
of-dl download --all           # Tutte le chat
of-dl download --chat 1 --no-drm   # Salta video Widevine
of-dl drm-status               # Stato CDM / mp4decrypt / ffmpeg
```

## Struttura download

```
downloads/
└── creator_username/
    └── chat_123456/
        ├── 2024-01-15T10:30:00_image_789.jpg
        ├── 2024-01-15T11:00:00_video_790.mp4
        └── metadata.json
```

## Configurazione (`config.py`)

| Opzione | Default | Descrizione |
|---------|---------|-------------|
| `download_path` | `./downloads` | Cartella output |
| `max_workers` | `3` | Download paralleli |
| `timeout` | `60` | Timeout richieste (s) |
| `retry_attempts` | `3` | Tentativi per file |
| `save_metadata` | `true` | Salva `metadata.json` |
| `video_quality` | `source` | Qualità video (url_picker) |
| `download_drm` | `true` | Scarica video Widevine se CDM configurato |

## Architettura

```
auth.json → OFSession (UltimaScraperAPI)
                ├── get_chats / get_messages
                ├── url_picker → media diretti
                └── OnlyDRM → drm_download.py → MP4
```

## Gestione errori

| Situazione | Comportamento |
|------------|---------------|
| Token scaduto | Messaggio + `of-dl login` |
| Rate limit | Backoff automatico (UltimaScraperAPI) |
| DRM senza CDM | Skip con conteggio in riepilogo |
| Ctrl+C | Stato in `download_state.json` per ripresa |

## Licenza

Uso personale/educativo. Backend UltimaScraperAPI: AGPL-3.0.
