"""Handler menu principale e impostazioni."""

from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from auth_guard import reject_unauthorized
from bot_conversation import clear_login_from_update
from handlers.login import start_login_flow
from keyboards import (
    LOGIN_HELP_TEXT,
    main_menu_keyboard,
    main_menu_text,
    settings_keyboard,
    settings_text,
)
from orchestrator import auth_is_configured, verify_of_auth
from settings import get_chat_count, set_chat_count
from tg_text import PARSE_MODE, e


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await reject_unauthorized(update):
        return
    clear_login_from_update(update, context)
    message = update.effective_message
    if not message:
        return
    await message.reply_text(
        main_menu_text(),
        parse_mode=PARSE_MODE,
        reply_markup=main_menu_keyboard(),
    )


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await reject_unauthorized(update):
        return
    from handlers.login import login_cancel

    await login_cancel(update, context)


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await reject_unauthorized(update):
        return

    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()

    data = query.data
    clear_login_from_update(update, context)

    if data == "menu:login":
        await start_login_flow(update, context)
        return

    if data == "menu:home":
        await query.edit_message_text(
            main_menu_text(),
            parse_mode=PARSE_MODE,
            reply_markup=main_menu_keyboard(),
        )
        return

    if data == "menu:settings":
        await query.edit_message_text(
            settings_text(),
            parse_mode=PARSE_MODE,
            reply_markup=settings_keyboard(),
        )
        return

    if data == "menu:login_help":
        await query.edit_message_text(
            LOGIN_HELP_TEXT,
            parse_mode=PARSE_MODE,
            reply_markup=main_menu_keyboard(),
        )
        return

    if data == "menu:status":
        ready, hint = auth_is_configured()
        if not ready:
            await query.edit_message_text(
                f"❌ OnlyFans non configurato.\n{e(hint)}",
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
            return
        status = await query.edit_message_text("Controllo sessione OnlyFans...")
        try:
            result = await verify_of_auth()
            profile = result["profile"]
            username = profile.get("username") or profile.get("name")
            drm = "✅" if result["drm_enabled"] else "❌ (video DRM saltati)"
            await status.edit_text(
                f"✅ Sessione valida: @{e(username)}\n"
                f"DRM: {drm}\n"
                f"Chat in coda: {get_chat_count()}",
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
        except Exception as exc:
            await status.edit_text(
                f"❌ Sessione non valida: {e(exc)}\nRifai il login.",
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
        return

    if data == "menu:download":
        from handlers.download import start_download_job

        await start_download_job(update, context)
        return


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await reject_unauthorized(update):
        return

    query = update.callback_query
    if not query or not query.data:
        return
    await query.answer()
    clear_login_from_update(update, context)

    if query.data == "settings:noop":
        return

    count = get_chat_count()
    if query.data == "settings:inc":
        count = set_chat_count(count + 1)
    elif query.data == "settings:dec":
        count = set_chat_count(count - 1)

    await query.edit_message_text(
        settings_text(count),
        parse_mode=PARSE_MODE,
        reply_markup=settings_keyboard(),
    )
