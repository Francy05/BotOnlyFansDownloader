"""Entry point bot Telegram OF Chat Downloader."""

from __future__ import annotations

import logging
import sys

from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot_config import (
    ALLOWED_USER_IDS,
    BOT_TOKEN,
    BOT_SECRETS_FILE,
    OF_DOWNLOADER_DIR,
    TELEGRAM_LOCAL_API_URL,
    TELEGRAM_USE_LOCAL_API,
    bot_config_help,
    ensure_bot_secrets_template,
)
from bot_conversation import LOGIN_STEP_KEY
from handlers.login import login_cancel, login_text_handler
from handlers.menu import cmd_cancel, cmd_start, menu_callback, settings_callback
from keyboards import main_menu_keyboard
from tg_text import PARSE_MODE, e

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def _validate_env() -> None:
    if ensure_bot_secrets_template():
        logger.error(
            "Creato %s dal template. Modifica token e user ID, poi riavvia.\n%s",
            BOT_SECRETS_FILE,
            bot_config_help(),
        )
        sys.exit(1)
    if not BOT_TOKEN:
        logger.error("Token bot mancante. %s", bot_config_help())
        sys.exit(1)
    if not OF_DOWNLOADER_DIR.is_dir():
        logger.error("Cartella of_chat_downloader non trovata: %s", OF_DOWNLOADER_DIR)
        sys.exit(1)


async def _login_text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not context.user_data.get(LOGIN_STEP_KEY):
        return
    await login_text_handler(update, context)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Errore non gestito", exc_info=context.error)
    if not isinstance(update, Update):
        return
    text = f"❌ Errore interno: {e(context.error)}"
    try:
        if update.callback_query and update.callback_query.message:
            await update.callback_query.message.reply_text(
                text,
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
        elif update.effective_message:
            await update.effective_message.reply_text(
                text,
                parse_mode=PARSE_MODE,
            )
    except Exception:
        pass


def build_app() -> Application:
    builder = Application.builder().token(BOT_TOKEN)
    if TELEGRAM_USE_LOCAL_API:
        base = TELEGRAM_LOCAL_API_URL
        builder = (
            builder.base_url(f"{base}/bot")
            .base_file_url(f"{base}/file/bot")
            .local_mode(True)
        )
        logger.info("Bot API locale attiva: %s (upload fino a ~2 GB)", base)

    app = builder.build()

    # Menu e comandi sempre attivi (group 0)
    app.add_handler(CommandHandler("start", cmd_start), group=0)
    app.add_handler(CommandHandler("cancel", cmd_cancel), group=0)
    app.add_handler(CallbackQueryHandler(login_cancel, pattern="^login:cancel$"), group=0)
    app.add_handler(CallbackQueryHandler(settings_callback, pattern="^settings:"), group=0)
    app.add_handler(CallbackQueryHandler(menu_callback, pattern="^menu:"), group=0)

    # Testo solo durante login OF
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, _login_text_router),
        group=1,
    )

    app.add_error_handler(error_handler)
    return app


def main() -> None:
    _validate_env()
    app = build_app()
    logger.info(
        "Bot avviato. Utenti autorizzati: %s",
        "tutti" if not ALLOWED_USER_IDS else str(sorted(ALLOWED_USER_IDS)),
    )
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
