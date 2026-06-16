"""Utility per resettare flussi conversazione bot."""

from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

LOGIN_STEP_KEY = "of_login_step"
LOGIN_AUTH_KEY = "of_auth"


def clear_login_flow(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop(LOGIN_STEP_KEY, None)
    context.user_data.pop(LOGIN_AUTH_KEY, None)


def is_login_active(context: ContextTypes.DEFAULT_TYPE) -> bool:
    return bool(context.user_data.get(LOGIN_STEP_KEY))


def clear_login_from_update(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    clear_login_flow(context)
