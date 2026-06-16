"""Utility condivise per il bot Telegram."""

from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from bot_config import ALLOWED_USER_IDS, bot_config_help


def is_authorized(update: Update) -> bool:
    user = update.effective_user
    if not user:
        return False
    if not ALLOWED_USER_IDS:
        return True
    return user.id in ALLOWED_USER_IDS


async def reject_unauthorized(update: Update) -> bool:
    if is_authorized(update):
        return False
    if update.effective_message:
        await update.effective_message.reply_text(
            f"Non autorizzato. Aggiungi il tuo user ID in data/bot.json oppure "
            f"imposta TELEGRAM_ALLOWED_USER_IDS. {bot_config_help()}"
        )
    return True
