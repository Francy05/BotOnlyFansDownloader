"""Gestione stato download per ripresa dopo interruzione."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from config import STATE_FILE

logger = logging.getLogger(__name__)


def load_state(path: Path | None = None) -> dict[str, Any]:
    """Carica stato download da file."""
    target = path or STATE_FILE
    if not target.exists():
        return {"completed": {}, "in_progress": None}
    with target.open(encoding="utf-8") as fh:
        return json.load(fh)


def save_state(state: dict[str, Any], path: Path | None = None) -> None:
    """Salva stato download."""
    target = path or STATE_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, ensure_ascii=False)


def mark_completed(chat_id: str, media_id: str | int, path: Path | None = None) -> None:
    """Segna un media come scaricato."""
    state = load_state(path)
    completed = state.setdefault("completed", {})
    chat_done = completed.setdefault(str(chat_id), [])
    media_key = str(media_id)
    if media_key not in chat_done:
        chat_done.append(media_key)
    state["in_progress"] = None
    save_state(state, path)


def set_in_progress(chat_id: str, media_ids: list[str | int], path: Path | None = None) -> None:
    """Salva download in corso."""
    state = load_state(path)
    state["in_progress"] = {
        "chat_id": str(chat_id),
        "pending": [str(mid) for mid in media_ids],
    }
    save_state(state, path)


def is_completed(chat_id: str, media_id: str | int, path: Path | None = None) -> bool:
    """Verifica se un media è già stato scaricato."""
    state = load_state(path)
    return str(media_id) in state.get("completed", {}).get(str(chat_id), [])
