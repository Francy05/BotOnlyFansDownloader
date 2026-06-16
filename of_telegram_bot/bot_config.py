"""Configurazione bot Telegram (wrapper OF Chat Downloader)."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
SETTINGS_FILE = DATA_DIR / "settings.json"
BOT_SECRETS_FILE = DATA_DIR / "bot.json"
BOT_SECRETS_EXAMPLE = BASE_DIR / "bot.example.json"

# Percorso al package of_chat_downloader (auth, drm, downloads)
OF_DOWNLOADER_DIR = BASE_DIR.parent / "of_chat_downloader"

DEFAULT_SETTINGS = {
    "chat_count": 5,
}

DEFAULT_BOT_SECRETS: dict[str, Any] = {
    "bot_token": "",
    "allowed_user_ids": [],
    "local_api_url": "",
}

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _load_bot_secrets_file() -> dict[str, Any]:
    if not BOT_SECRETS_FILE.exists():
        return {}
    try:
        with BOT_SECRETS_FILE.open(encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def _parse_allowed_user_ids(raw: Any) -> set[int]:
    if raw is None:
        return set()
    if isinstance(raw, int):
        return {raw}
    if isinstance(raw, str):
        return {
            int(part.strip())
            for part in raw.split(",")
            if part.strip().isdigit()
        }
    if isinstance(raw, list):
        result: set[int] = set()
        for item in raw:
            if isinstance(item, int):
                result.add(item)
            elif isinstance(item, str) and item.strip().isdigit():
                result.add(int(item.strip()))
        return result
    return set()


def _first_non_empty(*values: str) -> str:
    for value in values:
        if value and value.strip():
            return value.strip()
    return ""


def load_bot_config() -> dict[str, Any]:
    """
    Carica configurazione bot.
    Priorità: variabili d'ambiente > data/bot.json > default.
    """
    file_cfg = _load_bot_secrets_file()

    bot_token = _first_non_empty(
        os.environ.get("TELEGRAM_BOT_TOKEN", ""),
        str(file_cfg.get("bot_token", "")),
    )

    allowed_user_ids = _parse_allowed_user_ids(
        os.environ.get("TELEGRAM_ALLOWED_USER_IDS", "")
    )
    if not allowed_user_ids:
        allowed_user_ids = _parse_allowed_user_ids(file_cfg.get("allowed_user_ids"))

    local_api_url = _first_non_empty(
        os.environ.get("TELEGRAM_LOCAL_API_URL", ""),
        str(file_cfg.get("local_api_url", "")),
    ).rstrip("/")

    return {
        "bot_token": bot_token,
        "allowed_user_ids": allowed_user_ids,
        "local_api_url": local_api_url,
    }


_cfg = load_bot_config()

BOT_TOKEN: str = _cfg["bot_token"]
ALLOWED_USER_IDS: set[int] = _cfg["allowed_user_ids"]
TELEGRAM_LOCAL_API_URL: str = _cfg["local_api_url"]
TELEGRAM_USE_LOCAL_API = bool(TELEGRAM_LOCAL_API_URL)

# Limite upload Bot API standard (Telegram cloud)
TELEGRAM_MAX_UPLOAD_BYTES = 49 * 1024 * 1024

if TELEGRAM_USE_LOCAL_API:
    # Limite pratico con server locale (documentazione Telegram: 2000 MB)
    TELEGRAM_MAX_UPLOAD_BYTES = 1900 * 1024 * 1024

_compress = os.environ.get("TELEGRAM_COMPRESS_LARGE_VIDEOS", "true").strip().lower()
TELEGRAM_COMPRESS_LARGE_VIDEOS = _compress not in ("0", "false", "no", "off")


def ensure_bot_secrets_template() -> bool:
    """Crea data/bot.json dal template se manca. Restituisce True se creato ora."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if BOT_SECRETS_FILE.exists() or not BOT_SECRETS_EXAMPLE.is_file():
        return False
    shutil.copy(BOT_SECRETS_EXAMPLE, BOT_SECRETS_FILE)
    return True


def bot_config_help() -> str:
    return (
        f"Copia {BOT_SECRETS_EXAMPLE.name} in {BOT_SECRETS_FILE} "
        f"e inserisci token e user ID, oppure usa le variabili d'ambiente "
        f"TELEGRAM_BOT_TOKEN e TELEGRAM_ALLOWED_USER_IDS."
    )

