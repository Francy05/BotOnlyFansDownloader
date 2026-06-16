"""Orchestrazione download OnlyFans per il bot (usa of_chat_downloader senza modificarlo)."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, AsyncIterator

from bot_config import OF_DOWNLOADER_DIR

# Import dal package OF installato o dalla cartella sibling
if str(OF_DOWNLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(OF_DOWNLOADER_DIR))

from auth import AuthError, load_auth, save_auth  # noqa: E402
from config import AUTH_FILE, CONFIG as OF_CONFIG, resolve_download_path  # noqa: E402
from downloader import ChatDownloader, MediaItem  # noqa: E402
from of_session import OFSession, SessionError  # noqa: E402
from state import is_completed, mark_completed, load_state, save_state  # noqa: E402

logger = logging.getLogger(__name__)


class BotOFSession(OFSession):
    """
    OFSession sicura dentro il bot Telegram.

    Il close() originale cancella *tutti* i task asyncio del loop e uccide il polling PTB.
    """

    async def close(self) -> None:
        if self.authed:
            try:
                await self.authed.get_requester().active_session.close()
            except Exception:
                pass
        self.authed = None
        self.api = None


class EventKind(str, Enum):
    INFO = "info"
    CHAT_START = "chat_start"
    VIDEO_START = "video_start"
    VIDEO_DONE = "video_done"
    VIDEO_SKIP = "video_skip"
    VIDEO_FAIL = "video_fail"
    VIDEO_TOO_LARGE = "video_too_large"
    CHAT_DONE = "chat_done"
    DONE = "done"
    ERROR = "error"


@dataclass
class DownloadEvent:
    kind: EventKind
    message: str
    chat: dict[str, Any] | None = None
    item: MediaItem | None = None
    file_path: Path | None = None
    error: str | None = None


def auth_is_configured() -> tuple[bool, str]:
    try:
        load_auth()
        return True, ""
    except AuthError as exc:
        return False, str(exc)


def save_of_auth(auth_data: dict[str, Any]) -> None:
    save_auth(auth_data, AUTH_FILE)


async def verify_of_auth(auth_data: dict[str, Any] | None = None) -> dict[str, Any]:
    session = BotOFSession()
    try:
        await session.connect(auth=auth_data)
        profile = await session.get_me()
        return {
            "profile": profile,
            "drm_enabled": session.drm_enabled,
        }
    finally:
        await session.close()


def _sort_chats_by_last_message(chats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        chats,
        key=lambda chat: chat.get("last_message_at") or "",
        reverse=True,
    )


def unmark_completed(chat_id: str, media_id: str | int) -> None:
    """Rimuove un media dallo stato se il file non esiste più."""
    state = load_state()
    completed = state.setdefault("completed", {})
    chat_done = completed.get(str(chat_id))
    if not chat_done:
        return
    key = str(media_id)
    if key in chat_done:
        chat_done.remove(key)
        if not chat_done:
            completed.pop(str(chat_id), None)
        save_state(state)


def _file_ready(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > 0


async def iter_sequential_video_downloads(
    chat_count: int,
    *,
    download_drm: bool = True,
) -> AsyncIterator[DownloadEvent]:
    """
    Scarica video dalle prime N chat (per ultimo messaggio), una chat alla volta,
    un video alla volta. Riutilizza skip/stato di of_chat_downloader.
    """
    session = BotOFSession()
    downloader = ChatDownloader(session)

    try:
        await session.connect()
        profile = await session.get_me()
        username = profile.get("username") or profile.get("name") or "?"
        yield DownloadEvent(
            EventKind.INFO,
            f"Connesso come @{username}. DRM: {'sì' if session.drm_enabled else 'no'}",
        )

        chats = await session.get_chats()
        if not chats:
            yield DownloadEvent(EventKind.ERROR, "Nessuna chat trovata su OnlyFans.")
            return

        ordered = _sort_chats_by_last_message(chats)[:chat_count]
        yield DownloadEvent(
            EventKind.INFO,
            f"Code: {len(ordered)} chat (ultime per messaggio).\n"
            f"Salvataggio locale: {resolve_download_path()}",
        )

        want_drm = download_drm and OF_CONFIG.get("download_drm", True)
        drm_available = session.drm_enabled

        for index, chat in enumerate(ordered, start=1):
            chat_id = str(chat["id"])
            creator = chat.get("username") or chat.get("name") or chat_id
            output_dir = downloader.get_output_dir(chat)
            output_dir.mkdir(parents=True, exist_ok=True)

            yield DownloadEvent(
                EventKind.CHAT_START,
                f"Chat {index}/{len(ordered)}: @{creator}",
                chat=chat,
            )

            messages = await session.get_chat_messages(chat)
            items = downloader.extract_media_from_messages(messages, "video")
            if not items:
                yield DownloadEvent(
                    EventKind.CHAT_DONE,
                    f"Nessun video in @{creator}.",
                    chat=chat,
                )
                continue

            user_model = chat.get("_user_model")
            chat_downloaded = 0
            chat_skipped = 0
            chat_failed = 0

            for item in items:
                dest = output_dir / downloader._build_filename(item)

                if is_completed(chat_id, item.media_id):
                    if _file_ready(dest):
                        chat_skipped += 1
                        yield DownloadEvent(
                            EventKind.VIDEO_DONE,
                            f"Già presente, invio: {dest.name}",
                            chat=chat,
                            item=item,
                            file_path=dest,
                        )
                        continue
                    unmark_completed(chat_id, item.media_id)
                    yield DownloadEvent(
                        EventKind.INFO,
                        f"Stato obsoleto per {item.media_id} (file assente), riscarico...",
                    )

                if _file_ready(dest):
                    chat_skipped += 1
                    mark_completed(chat_id, item.media_id)
                    yield DownloadEvent(
                        EventKind.VIDEO_DONE,
                        f"File già presente, invio: {dest.name}",
                        chat=chat,
                        item=item,
                        file_path=dest,
                    )
                    continue

                yield DownloadEvent(
                    EventKind.VIDEO_START,
                    f"Download @{creator} — video {item.media_id}"
                    + (" (DRM)" if item.is_drm else ""),
                    chat=chat,
                    item=item,
                )

                result, error = await downloader._download_one(
                    item,
                    output_dir,
                    user_model,
                    want_drm,
                    drm_available,
                )

                if result == "ok":
                    if not _file_ready(dest):
                        chat_failed += 1
                        yield DownloadEvent(
                            EventKind.VIDEO_FAIL,
                            f"File non creato: {dest.name}",
                            chat=chat,
                            item=item,
                            error="Il download è terminato senza creare il file su disco.",
                        )
                        continue
                    chat_downloaded += 1
                    mark_completed(chat_id, item.media_id)
                    yield DownloadEvent(
                        EventKind.VIDEO_DONE,
                        f"Scaricato: {dest.name}",
                        chat=chat,
                        item=item,
                        file_path=dest,
                    )
                elif result in ("skipped", "drm_skip"):
                    if _file_ready(dest):
                        chat_downloaded += 1
                        mark_completed(chat_id, item.media_id)
                        yield DownloadEvent(
                            EventKind.VIDEO_DONE,
                            f"Invio file esistente: {dest.name}",
                            chat=chat,
                            item=item,
                            file_path=dest,
                        )
                    else:
                        chat_skipped += 1
                        yield DownloadEvent(
                            EventKind.VIDEO_SKIP,
                            error or "Saltato",
                            chat=chat,
                            item=item,
                        )
                else:
                    chat_failed += 1
                    yield DownloadEvent(
                        EventKind.VIDEO_FAIL,
                        f"Fallito {item.media_id}",
                        chat=chat,
                        item=item,
                        error=error,
                    )

            yield DownloadEvent(
                EventKind.CHAT_DONE,
                f"@{creator}: {chat_downloaded} ok, {chat_skipped} skip, {chat_failed} errori",
                chat=chat,
            )

        yield DownloadEvent(EventKind.DONE, "Coda download completata.")

    except AuthError as exc:
        yield DownloadEvent(EventKind.ERROR, f"Auth OnlyFans: {exc}")
    except SessionError as exc:
        yield DownloadEvent(EventKind.ERROR, f"API OnlyFans: {exc}")
    except Exception as exc:
        logger.exception("Errore orchestrator")
        yield DownloadEvent(EventKind.ERROR, f"{type(exc).__name__}: {exc}")
    finally:
        await session.close()
