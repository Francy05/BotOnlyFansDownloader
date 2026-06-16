"""Impostazioni utente persistenti (es. numero chat da processare)."""

from __future__ import annotations

import json
from typing import Any

from bot_config import DEFAULT_SETTINGS, SETTINGS_FILE


def load_settings() -> dict[str, Any]:
    if not SETTINGS_FILE.exists():
        return dict(DEFAULT_SETTINGS)
    with SETTINGS_FILE.open(encoding="utf-8") as fh:
        data = json.load(fh)
    merged = dict(DEFAULT_SETTINGS)
    merged.update(data)
    return merged


def save_settings(settings: dict[str, Any]) -> None:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with SETTINGS_FILE.open("w", encoding="utf-8") as fh:
        json.dump(settings, fh, indent=2, ensure_ascii=False)


def get_chat_count() -> int:
    return max(1, min(50, int(load_settings().get("chat_count", 5))))


def set_chat_count(count: int) -> int:
    settings = load_settings()
    settings["chat_count"] = max(1, min(50, int(count)))
    save_settings(settings)
    return settings["chat_count"]
