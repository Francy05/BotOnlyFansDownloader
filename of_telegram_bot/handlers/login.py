"""Login OnlyFans guidato in chat (state machine, senza ConversationHandler)."""

from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from auth_guard import reject_unauthorized
from bot_config import DEFAULT_USER_AGENT
from bot_conversation import LOGIN_AUTH_KEY, LOGIN_STEP_KEY, clear_login_flow
from keyboards import login_cancel_keyboard, main_menu_keyboard, main_menu_text
from orchestrator import save_of_auth, verify_of_auth
from tg_text import PARSE_MODE, bold, code, e

LOGIN_PROMPT = (
    f"🔐 {bold('Login OnlyFans')}\n\n"
    f"Invia il valore del cookie {code('sess')}.\n"
    "Trovalo in DevTools → Network → Cookie oppure nell'header Cookie "
    "della richiesta API."
)


async def start_login_flow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await reject_unauthorized(update):
        return

    clear_login_flow(context)
    context.user_data[LOGIN_AUTH_KEY] = {}
    context.user_data[LOGIN_STEP_KEY] = "sess"

    query = update.callback_query
    if query:
        await query.edit_message_text(
            LOGIN_PROMPT,
            parse_mode=PARSE_MODE,
            reply_markup=login_cancel_keyboard(),
        )
    elif update.message:
        await update.message.reply_text(
            LOGIN_PROMPT,
            parse_mode=PARSE_MODE,
            reply_markup=login_cancel_keyboard(),
        )


async def login_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if query:
        await query.answer()
        await query.edit_message_text(
            main_menu_text(),
            parse_mode=PARSE_MODE,
            reply_markup=main_menu_keyboard(),
        )
    elif update.message:
        await update.message.reply_text(
            main_menu_text(),
            parse_mode=PARSE_MODE,
            reply_markup=main_menu_keyboard(),
        )
    clear_login_flow(context)


async def login_text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Gestisce messaggi testuali solo durante il flusso login."""
    if await reject_unauthorized(update):
        return
    if not update.message or not update.message.text:
        return

    step = context.user_data.get(LOGIN_STEP_KEY)
    if not step:
        return

    text = update.message.text.strip()
    auth = context.user_data.setdefault(LOGIN_AUTH_KEY, {})

    if step == "sess":
        auth["sess"] = text
        context.user_data[LOGIN_STEP_KEY] = "auth_id"
        await update.message.reply_text(
            f"Ora invia {code('auth_id')} (sempre dal cookie):",
            parse_mode=PARSE_MODE,
            reply_markup=login_cancel_keyboard(),
        )
        return

    if step == "auth_id":
        auth["auth_id"] = text
        context.user_data[LOGIN_STEP_KEY] = "auth_uid"
        await update.message.reply_text(
            f"Invia {code('auth_uid_')} (lascia {code('-')} se non usi 2FA):",
            parse_mode=PARSE_MODE,
            reply_markup=login_cancel_keyboard(),
        )
        return

    if step == "auth_uid":
        if text != "-":
            auth["auth_uid_"] = text
        context.user_data[LOGIN_STEP_KEY] = "user_agent"
        await update.message.reply_text(
            f"Invia {code('User-Agent')} del browser\n"
            f"(oppure invia {code('-')} per default):\n"
            f"{code(DEFAULT_USER_AGENT[:80] + '...')}",
            parse_mode=PARSE_MODE,
            reply_markup=login_cancel_keyboard(),
        )
        return

    if step == "user_agent":
        auth["user_agent"] = DEFAULT_USER_AGENT if text == "-" else text
        context.user_data[LOGIN_STEP_KEY] = "x_bc"
        await update.message.reply_text(
            f"Infine invia {code('x-bc')} (header della richiesta "
            f"{code('init')} / {code('users/me')}).\n"
            "È obbligatorio per le API OnlyFans.",
            parse_mode=PARSE_MODE,
            reply_markup=login_cancel_keyboard(),
        )
        return

    if step == "x_bc":
        auth["x-bc"] = text
        required = ("sess", "auth_id", "user_agent", "x-bc")
        missing = [key for key in required if not auth.get(key)]
        if missing:
            await update.message.reply_text(
                f"Campi mancanti: {', '.join(missing)}. Ricomincia con /start → Login."
            )
            clear_login_flow(context)
            return

        status = await update.message.reply_text("Verifica credenziali OnlyFans...")
        try:
            result = await verify_of_auth(auth)
            save_of_auth(auth)
            profile = result["profile"]
            username = profile.get("username") or profile.get("name")
            drm = "attivo" if result["drm_enabled"] else "non configurato"
            await status.edit_text(
                f"✅ Autenticato come @{e(username)}\nDRM Widevine: {drm}",
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
        except Exception as exc:
            await status.edit_text(
                f"❌ Login fallito: {e(exc)}\nRiprova da /start → Login.",
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
        finally:
            clear_login_flow(context)
