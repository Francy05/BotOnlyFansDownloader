"""Backend OnlyFans basato su UltimaScraperAPI."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from ultima_scraper_api.apis.onlyfans.classes.extras import endpoint_links
from ultima_scraper_api.apis.onlyfans.classes.only_drm import OnlyDRM
from ultima_scraper_api.apis.onlyfans.onlyfans import OnlyFansAPI

from auth import AuthError, auth_to_ultima, load_auth
from config import CONFIG, build_ultima_config, drm_is_configured

T = TypeVar("T")

logger = logging.getLogger(__name__)


class SessionError(Exception):
    """Errore sessione OnlyFans."""


class OFSession:
    """Sessione async OnlyFans tramite UltimaScraperAPI."""

    def __init__(self) -> None:
        self._config = build_ultima_config()
        self.api: OnlyFansAPI | None = None
        self.authed = None

    async def _ensure_api(self) -> OnlyFansAPI:
        """OnlyFansAPI richiede un event loop attivo — init lazy in async."""
        if self.api is None:
            self.api = OnlyFansAPI(self._config)
        return self.api

    async def connect(self, auth: dict[str, Any] | None = None) -> None:
        """Login da auth.json o da dict auth locale passato esplicitamente."""
        api = await self._ensure_api()
        auth_json = auth_to_ultima(auth) if auth else auth_to_ultima(load_auth())
        self.authed = await api.login(auth_json=auth_json)
        if not self.authed or not self.authed.is_authed():
            raise AuthError(
                "Login OnlyFans fallito. Verifica auth.json ed esegui 'of-dl login'."
            )
        self._init_drm()

    def _init_drm(self) -> None:
        if not drm_is_configured():
            logger.info("Widevine CDM non configurato — i video DRM verranno saltati")
            return
        if not self.authed:
            return
        try:
            self.authed.drm = OnlyDRM(
                self._config.settings.drm.device_client_blob_filepath,
                self._config.settings.drm.device_private_key_filepath,
                self.authed,
            )
            logger.info("Widevine CDM inizializzato")
        except Exception as exc:
            logger.warning("Impossibile inizializzare DRM: %s", exc)
            self.authed.drm = None

    @property
    def drm_enabled(self) -> bool:
        return bool(self.authed and self.authed.drm)

    async def close(self) -> None:
        if self.authed:
            try:
                await self.authed.get_requester().active_session.close()
            except Exception:
                pass
        self.authed = None
        await self._cancel_background_tasks()

    @staticmethod
    async def _cancel_background_tasks() -> None:
        """Evita warning 'Task exception was never retrieved' da UltimaScraperAPI."""
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)

    async def get_me(self) -> dict[str, Any]:
        self._ensure_authed()
        user = self.authed.user
        return {
            "id": user.id,
            "username": user.username,
            "name": user.name,
        }

    def _normalize_chat(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Normalizza chat dal JSON API senza ChatModel (più veloce)."""
        user_raw = raw.get("withUser") or {}
        user = self.authed.resolve_user(user_raw)
        last_msg = raw.get("lastMessage") or {}
        return {
            "id": str(raw.get("id") or user_raw.get("id") or user.id),
            "username": (
                user.username
                or user_raw.get("username")
                or user.name
                or f"u{user.id}"
            ),
            "name": user.name or user_raw.get("name") or user.username or "Sconosciuto",
            "avatar": user_raw.get("avatar")
            or (user_raw.get("avatarThumbs") or {}).get("c50"),
            "last_message": last_msg.get("text") or "",
            "last_message_at": last_msg.get("createdAt"),
            "raw": raw,
            "_user_model": user,
        }

    async def get_chats(
        self,
        max_pages: int | None = None,
    ) -> list[dict[str, Any]]:
        """Lista chat con paginazione diretta (1 pagina = 50 chat di default)."""
        self._ensure_authed()
        limit = CONFIG["chats_limit"]
        pages_cap = CONFIG["chats_max_pages"] if max_pages is None else max_pages
        offset = 0
        raw_chats: list[dict[str, Any]] = []
        requester = self.authed.get_requester()
        page = 0

        while True:
            page += 1
            link = endpoint_links(
                global_limit=limit, global_offset=offset
            ).list_chats
            data = await requester.json_request(link)
            if data.get("error"):
                raise SessionError(
                    f"Errore API chat ({data['error'].get('code')}): "
                    f"{data['error'].get('message')}"
                )
            batch = data.get("list") or []
            if not batch:
                break
            raw_chats.extend(batch)
            if not data.get("hasMore"):
                break
            if pages_cap and page >= pages_cap:
                logger.info(
                    "Chat: caricate %s pagine (max %s). "
                    "Per tutte le chat aumenta chats_max_pages in config.py",
                    page,
                    pages_cap,
                )
                break
            offset += len(batch)

        return [self._normalize_chat(raw) for raw in raw_chats]

    async def get_chat_messages(
        self,
        chat: dict[str, Any],
        max_pages: int | None = None,
    ) -> list[dict[str, Any]]:
        """Messaggi chat con paginazione diretta."""
        self._ensure_authed()
        chat_id = str(chat["id"])
        limit = CONFIG["messages_limit"]
        pages_cap = CONFIG["messages_max_pages"] if max_pages is None else max_pages
        messages: list[dict[str, Any]] = []
        cursor_id: int | None = None
        requester = self.authed.get_requester()
        links = endpoint_links()
        page = 0

        while True:
            page += 1
            if cursor_id is None:
                link = (
                    f"{links.full_url_path}/chats/{chat_id}/messages"
                    f"?limit={limit}&order=desc&skip_users=all"
                )
            else:
                link = (
                    f"{links.full_url_path}/chats/{chat_id}/messages"
                    f"?limit={limit}&id={cursor_id}&order=desc&skip_users=all"
                )

            data = await requester.json_request(link)
            if data.get("error"):
                raise SessionError(
                    f"Errore API messaggi ({data['error'].get('code')}): "
                    f"{data['error'].get('message')}"
                )
            batch = data.get("list") or []
            if not batch:
                break
            messages.extend(batch)
            if not data.get("hasMore"):
                break
            if pages_cap and page >= pages_cap:
                break
            oldest_id = min(msg.get("id", 0) for msg in batch if msg.get("id"))
            if oldest_id == cursor_id:
                break
            cursor_id = oldest_id

        return messages

    async def download_bytes(self, url: str, cookies: str = "") -> bytes:
        self._ensure_authed()
        requester = self.authed.get_requester()
        response = await requester.request(
            url,
            premade_settings="",
            custom_cookies=cookies or None,
        )
        if not response:
            raise SessionError(f"Download fallito: {url[:120]}")
        return await response.read()

    def _ensure_authed(self) -> None:
        if not self.authed or not self.authed.is_authed():
            raise AuthError("Sessione non autenticata. Esegui 'of-dl login'.")


def run_async(coro):
    """Esegue coroutine async da contesto sincrono (CLI)."""
    return asyncio.run(coro)


async def run_with_session(
    callback: Callable[[OFSession], Awaitable[T]],
    auth: dict[str, Any] | None = None,
) -> T:
    """Connect → callback → close in un unico event loop."""
    session = OFSession()
    try:
        await session.connect(auth=auth)
        return await callback(session)
    finally:
        await session.close()


def run_with_session_sync(
    callback: Callable[[OFSession], Awaitable[T]],
    auth: dict[str, Any] | None = None,
) -> T:
    try:
        return asyncio.run(run_with_session(callback, auth))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
