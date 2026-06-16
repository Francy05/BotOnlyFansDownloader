"""Handler coda download e invio video in chat."""

from __future__ import annotations

import logging
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes

from auth_guard import reject_unauthorized
from bot_config import TELEGRAM_MAX_UPLOAD_BYTES
from keyboards import main_menu_keyboard
from orchestrator import (
    DownloadEvent,
    EventKind,
    auth_is_configured,
    iter_sequential_video_downloads,
)
from settings import get_chat_count
from tg_text import PARSE_MODE, bold, code, e, italic
from video_telegram import prepare_video_for_send

logger = logging.getLogger(__name__)

_JOB_KEY = "download_running"


async def start_download_job(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if await reject_unauthorized(update):
        return

    query = update.callback_query
    chat_id = update.effective_chat.id if update.effective_chat else None
    if not query or chat_id is None:
        return

    try:
        if context.application.bot_data.get(_JOB_KEY):
            await query.edit_message_text(
                "⏳ Download già in corso. Attendi il completamento.",
                reply_markup=main_menu_keyboard(),
            )
            return

        ready, hint = auth_is_configured()
        if not ready:
            await query.edit_message_text(
                f"❌ Configura prima OnlyFans (Login).\n{e(hint)}",
                parse_mode=PARSE_MODE,
                reply_markup=main_menu_keyboard(),
            )
            return

        count = get_chat_count()
        logger.info("Avvio download per chat_id=%s, N=%s", chat_id, count)
        await query.edit_message_text(
            f"▶️ Avvio download video dalle ultime {bold(count)} chat...\n"
            "Un video alla volta. I già scaricati vengono saltati.",
            parse_mode=PARSE_MODE,
            reply_markup=main_menu_keyboard(),
        )

        context.application.create_task(
            _run_download_job(context, chat_id, count),
            name=f"of-download-{chat_id}",
        )
    except Exception as exc:
        logger.exception("start_download_job fallito")
        await query.message.reply_text(
            f"❌ Impossibile avviare il download: {e(exc)}",
            parse_mode=PARSE_MODE,
            reply_markup=main_menu_keyboard(),
        )


async def _run_download_job(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    count: int,
) -> None:
    if context.application.bot_data.get(_JOB_KEY):
        return

    context.application.bot_data[_JOB_KEY] = True
    status_message = await context.bot.send_message(chat_id, "🔄 Preparazione...")

    try:
        async for event in iter_sequential_video_downloads(count):
            await _handle_event(context, chat_id, status_message.message_id, event)
    except Exception as exc:
        logger.exception("Download job fallito")
        await context.bot.send_message(
            chat_id,
            f"🛑 Errore download: {e(exc)}",
            parse_mode=PARSE_MODE,
        )
    finally:
        context.application.bot_data[_JOB_KEY] = False
        await context.bot.send_message(
            chat_id,
            "🏁 Sessione download terminata.",
            reply_markup=main_menu_keyboard(),
        )


async def _handle_event(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    status_msg_id: int,
    event: DownloadEvent,
) -> None:
    bot = context.bot

    if event.kind in {
        EventKind.INFO,
        EventKind.CHAT_START,
        EventKind.CHAT_DONE,
        EventKind.VIDEO_START,
        EventKind.VIDEO_SKIP,
        EventKind.VIDEO_FAIL,
        EventKind.DONE,
        EventKind.ERROR,
    }:
        prefix = {
            EventKind.INFO: "ℹ️",
            EventKind.CHAT_START: "💬",
            EventKind.CHAT_DONE: "✅",
            EventKind.VIDEO_START: "⬇️",
            EventKind.VIDEO_SKIP: "⏭️",
            EventKind.VIDEO_FAIL: "❌",
            EventKind.DONE: "🎉",
            EventKind.ERROR: "🛑",
        }.get(event.kind, "•")
        text = f"{prefix} {e(event.message)}"
        if event.error and event.kind in (EventKind.VIDEO_FAIL, EventKind.VIDEO_SKIP):
            text += f"\n{italic(event.error[:200])}"
        try:
            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=status_msg_id,
                text=text,
                parse_mode=PARSE_MODE,
            )
        except Exception:
            await bot.send_message(chat_id, text, parse_mode=PARSE_MODE)

    if event.kind == EventKind.VIDEO_DONE and event.file_path:
        await _send_video_file(bot, chat_id, event.file_path, event.message)


async def _send_video_file(bot, chat_id: int, path: Path, caption: str) -> None:
    if not path.is_file():
        logger.error("Video assente su disco: %s", path)
        await bot.send_message(
            chat_id,
            f"⚠️ File non trovato sul server:\n{code(path)}",
            parse_mode=PARSE_MODE,
        )
        return

    original_mb = path.stat().st_size / (1024 * 1024)

    try:
        prepared = await prepare_video_for_send(path)
        send_path = prepared.path
        caption_note = prepared.caption_note
        if send_path != path:
            new_mb = send_path.stat().st_size / (1024 * 1024)
            await bot.send_message(
                chat_id,
                f"🎬 Preparato per Telegram: {original_mb:.1f} MB → {new_mb:.1f} MB"
                f"{caption_note}",
                parse_mode=PARSE_MODE,
            )
        else:
            await bot.send_message(
                chat_id,
                f"📤 Invio video ({original_mb:.1f} MB)...",
                parse_mode=PARSE_MODE,
            )
    except Exception as exc:
        logger.exception("Preparazione video fallita per %s", path.name)
        await bot.send_message(
            chat_id,
            f"❌ Preparazione fallita ({original_mb:.1f} MB).\n"
            f"{e(exc)}\n\n"
            f"Originale salvato in:\n{code(path)}",
            parse_mode=PARSE_MODE,
        )
        return

    size = send_path.stat().st_size
    logger.info("Invio video %s (%s bytes) a chat %s", send_path.name, size, chat_id)

    if size > TELEGRAM_MAX_UPLOAD_BYTES:
        size_mb = size / (1024 * 1024)
        await bot.send_message(
            chat_id,
            f"⚠️ {code(send_path.name)} ancora troppo grande ({size_mb:.1f} MB).\n"
            f"Originale: {code(path)}",
            parse_mode=PARSE_MODE,
        )
        return

    full_caption = f"{caption}{caption_note}"[:1024]

    # Non passare width/height: Telegram li usa come hint e stretcha se non
    # coincidono col bitstream (il file locale è già corretto).
    send_kwargs: dict = {
        "chat_id": chat_id,
        "caption": full_caption,
        "supports_streaming": True,
        "read_timeout": 600,
        "write_timeout": 600,
    }

    try:
        with send_path.open("rb") as fh:
            await bot.send_video(video=fh, **send_kwargs)
        logger.info("Video inviato: %s", send_path.name)
    except Exception as exc:
        logger.warning("send_video fallito per %s: %s", send_path.name, exc)
        try:
            with send_path.open("rb") as fh:
                await bot.send_document(
                    chat_id=chat_id,
                    document=fh,
                    caption=full_caption,
                    read_timeout=600,
                    write_timeout=600,
                )
            logger.info("Documento inviato: %s", send_path.name)
        except Exception as exc2:
            logger.error("Invio fallito per %s: %s", send_path.name, exc2)
            await bot.send_message(
                chat_id,
                f"❌ Invio fallito per {code(send_path.name)}: {e(exc2)}\n"
                f"File locale: {code(path)}",
                parse_mode=PARSE_MODE,
            )
