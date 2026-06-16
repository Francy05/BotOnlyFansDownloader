"""Formattazione sicura messaggi Telegram (HTML)."""

from __future__ import annotations

import html

PARSE_MODE = "HTML"


def e(text: object) -> str:
    """Escape testo per HTML Telegram."""
    return html.escape(str(text), quote=False)


def bold(text: object) -> str:
    return f"<b>{e(text)}</b>"


def italic(text: object) -> str:
    return f"<i>{e(text)}</i>"


def code(text: object) -> str:
    return f"<code>{e(text)}</code>"
