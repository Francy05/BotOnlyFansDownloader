"""Compatibilità API — delega a UltimaScraperAPI via OFSession."""

from __future__ import annotations

from auth import AuthError
from of_session import OFSession, SessionError, run_with_session_sync

APIError = SessionError


class OnlyFansAPI:
    """Wrapper sincrono per la CLI (backend UltimaScraperAPI)."""

    def __init__(self, session: OFSession | None = None):
        self._session = session
        self._owned = session is None

    def _get_session(self) -> OFSession:
        if self._session is None:
            raise SessionError("Sessione non aperta — usa run_with_session_sync")
        return self._session

    @property
    def of_session(self):
        """Compatibilità con codice legacy."""
        session = self._get_session()
        return type("LegacySession", (), {"auth": session.authed})()

    def get_me(self):
        return run_with_session_sync(lambda s: s.get_me())

    def get_chats(self):
        return run_with_session_sync(lambda s: s.get_chats())

    def get_chat_messages(self, chat_id: str):
        async def _fetch(session: OFSession):
            chats = await session.get_chats()
            chat = next((c for c in chats if str(c["id"]) == str(chat_id)), None)
            if not chat:
                raise SessionError(f"Chat non trovata: {chat_id}")
            return await session.get_chat_messages(chat)

        return run_with_session_sync(_fetch)
