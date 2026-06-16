"""Tastiera inline e testi menu."""



from __future__ import annotations



from telegram import InlineKeyboardButton, InlineKeyboardMarkup



from orchestrator import auth_is_configured

from settings import get_chat_count

from tg_text import bold, code, e, italic





def main_menu_keyboard() -> InlineKeyboardMarkup:

    ready, _ = auth_is_configured()

    rows = [

        [InlineKeyboardButton("🔐 Login OnlyFans", callback_data="menu:login")],

        [

            InlineKeyboardButton(

                f"⚙️ Chat da processare ({get_chat_count()})",

                callback_data="menu:settings",

            )

        ],

        [InlineKeyboardButton("▶️ Start download video chat", callback_data="menu:download")],

        [InlineKeyboardButton("📊 Stato sessione", callback_data="menu:status")],

    ]

    if not ready:

        rows.append(

            [InlineKeyboardButton("ℹ️ Come fare login da telefono", callback_data="menu:login_help")]

        )

    return InlineKeyboardMarkup(rows)





def settings_keyboard() -> InlineKeyboardMarkup:

    count = get_chat_count()

    return InlineKeyboardMarkup(

        [

            [

                InlineKeyboardButton("➖", callback_data="settings:dec"),

                InlineKeyboardButton(f"{count} chat", callback_data="settings:noop"),

                InlineKeyboardButton("➕", callback_data="settings:inc"),

            ],

            [InlineKeyboardButton("◀️ Menu", callback_data="menu:home")],

        ]

    )





def login_cancel_keyboard() -> InlineKeyboardMarkup:

    return InlineKeyboardMarkup(

        [[InlineKeyboardButton("❌ Annulla login", callback_data="login:cancel")]]

    )





def main_menu_text() -> str:

    ready, hint = auth_is_configured()

    lines = [

        f"🦁 {bold('OnlyFans Chat Downloader')}",

        "",

        "Scarica video in chat di onlyfans (sistema di chat ultime per messaggio ricevuto) "

        "e li invia qui in chat.",

        "",

        f"Chat da processare: {bold(get_chat_count())}",

        f"OnlyFans: {'✅ configurato' if ready else '❌ non configurato'}",

    ]

    if not ready and hint:

        lines.append(italic(hint[:200]))

    return "\n".join(lines)





def settings_text(count: int | None = None) -> str:

    value = get_chat_count() if count is None else count

    return (

        f"⚙️ {bold('Chat da processare')}\n\n"

        f"Valore attuale: {bold(value)}\n\n"

        "Le chat sono ordinate per ultimo messaggio su OnlyFans. "

        "Il download procede una chat alla volta, un video alla volta."

    )





LOGIN_HELP_TEXT = (

    f"{bold('Login OnlyFans da telefono')}\n\n"

    "OnlyFans non ha login email/password via API: servono i cookie dal browser.\n\n"

    f"{bold('Opzione A — browser desktop')}\n"

    "1. Apri onlyfans.com e fai login\n"

    "2. F12 → Network → XHR → ricarica\n"

    f"3. Apri una richiesta {code('init')} o {code('users/me (consigliato)')}\n"

    f"4. Copia da Request Headers: {code('Cookie')} (sess, auth_id), "

    f"{code('User-Agent')}, {code('x-bc')}\n"

    "5. Nel bot: 🔐 Login e incolla i valori quando richiesto\n\n"

    f"{bold('Opzione B — telefono')}\n"
    "Usa un browser che permette di vedere i cookie/header (es. Kiwi Browser + "

    "estensione, o invia i valori da PC). In alternativa fai login dal bot "

    "incollando i valori che recuperi con un'app tipo HTTP Toolkit collegata al telefono.\n\n"

    f"I dati restano solo sul server in {code('auth.json')}."

)


