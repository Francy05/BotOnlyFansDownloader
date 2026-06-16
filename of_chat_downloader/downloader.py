"""Download media dalle chat OnlyFans (async + DRM Widevine)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from tqdm import tqdm
from ultima_scraper_api.apis.onlyfans import url_picker

from config import CONFIG, resolve_download_path
from drm_download import DRMDownloadError, download_drm_video
from of_session import OFSession
from state import is_completed, mark_completed, set_in_progress

logger = logging.getLogger(__name__)

MEDIA_TYPES = {
    "photo": "image",
    "image": "image",
    "video": "video",
    "gif": "gif",
    "audio": "audio",
}

EXTENSIONS = {
    "image": ".jpg",
    "video": ".mp4",
    "gif": ".gif",
    "audio": ".mp3",
}


@dataclass
class MediaItem:
    """Media scaricabile da un messaggio chat."""

    media_id: str
    media_type: str
    timestamp: str
    message_id: str
    can_view: bool = True
    is_drm: bool = False
    raw_media: dict[str, Any] = field(default_factory=dict)
    message_raw: dict[str, Any] = field(default_factory=dict)


class DownloadInterrupted(Exception):
    """Download interrotto dall'utente."""


class ChatDownloader:
    """Scarica media da chat OnlyFans via UltimaScraperAPI."""

    def __init__(self, session: OFSession):
        self.session = session
        self._interrupted = False

    def interrupt(self) -> None:
        self._interrupted = True

    @staticmethod
    def _safe_name(name: str) -> str:
        cleaned = re.sub(r'[<>:"/\\|?*]', "_", name.strip())
        return cleaned or "unknown"

    @staticmethod
    def is_drm_protected(media: dict[str, Any]) -> bool:
        files = media.get("files") or {}
        drm = files.get("drm")
        if not isinstance(drm, dict):
            return False
        manifest = drm.get("manifest") or {}
        return bool(manifest.get("dash") or manifest.get("hls"))

    def extract_media_from_messages(
        self,
        messages: list[dict[str, Any]],
        media_filter: str | list[str] | None = None,
    ) -> list[MediaItem]:
        items: list[MediaItem] = []
        seen: set[str] = set()
        allowed: set[str] | None = None
        if media_filter is not None:
            if isinstance(media_filter, str):
                allowed = {media_filter}
            else:
                allowed = set(media_filter)

        for message in messages:
            media_list = message.get("media") or []
            created_at = message.get("createdAt") or ""
            message_id = str(message.get("id", ""))

            for media in media_list:
                media_id = str(media.get("id", ""))
                if not media_id or media_id in seen:
                    continue
                seen.add(media_id)

                raw_type = (media.get("type") or "photo").lower()
                normalized = MEDIA_TYPES.get(raw_type, raw_type)
                if allowed is not None and normalized not in allowed:
                    continue
                if media.get("canView") is False:
                    continue

                is_drm = self.is_drm_protected(media)
                items.append(
                    MediaItem(
                        media_id=media_id,
                        media_type=normalized,
                        timestamp=created_at,
                        message_id=message_id,
                        can_view=media.get("canView", True),
                        is_drm=is_drm,
                        raw_media=media,
                        message_raw=message,
                    )
                )
        return items

    def get_output_dir(self, chat: dict[str, Any]) -> Path:
        creator = self._safe_name(chat.get("username") or chat.get("name", "unknown"))
        chat_id = chat.get("id", "0")
        return resolve_download_path() / creator / f"chat_{chat_id}"

    async def download_chat_async(
        self,
        chat: dict[str, Any],
        media_filter: str | list[str] | None = None,
        messages: list[dict[str, Any]] | None = None,
        download_drm: bool | None = None,
    ) -> dict[str, Any]:
        chat_id = str(chat["id"])
        output_dir = self.get_output_dir(chat)
        output_dir.mkdir(parents=True, exist_ok=True)

        if messages is None:
            messages = await self.session.get_chat_messages(chat)

        media_items = self.extract_media_from_messages(messages, media_filter)
        want_drm = (
            CONFIG["download_drm"] if download_drm is None else download_drm
        )
        drm_available = self.session.drm_enabled

        stats: dict[str, Any] = {
            "chat_id": chat_id,
            "username": chat.get("username"),
            "total": len(media_items),
            "downloaded": 0,
            "skipped": 0,
            "failed": 0,
            "drm_downloaded": 0,
            "drm_skipped": 0,
            "drm_failed": 0,
            "drm_protected": sum(1 for i in media_items if i.is_drm),
            "output_dir": str(output_dir),
            "by_type": {},
            "drm_ids": [i.media_id for i in media_items if i.is_drm],
            "failures": [],
        }

        for item in media_items:
            stats["by_type"][item.media_type] = stats["by_type"].get(item.media_type, 0) + 1

        to_process = [
            item for item in media_items
            if not is_completed(chat_id, item.media_id)
        ]
        stats["skipped"] = len(media_items) - len(to_process)

        if not to_process:
            return stats

        set_in_progress(chat_id, [i.media_id for i in to_process])
        user_model = chat.get("_user_model")
        semaphore = asyncio.Semaphore(CONFIG["max_workers"])

        async def _worker(item: MediaItem) -> tuple[str, MediaItem, str]:
            if self._interrupted:
                raise DownloadInterrupted("Interrotto dall'utente")
            async with semaphore:
                result, error = await self._download_one(
                    item, output_dir, user_model, want_drm, drm_available
                )
                return result, item, error

        with tqdm(total=len(to_process), desc="Download", unit="file") as bar:
            tasks = [asyncio.create_task(_worker(item)) for item in to_process]
            for task in asyncio.as_completed(tasks):
                if self._interrupted:
                    for t in tasks:
                        t.cancel()
                    raise DownloadInterrupted("Interrotto dall'utente")
                try:
                    result, item, error = await task
                except DownloadInterrupted:
                    raise
                except Exception as exc:
                    stats["failed"] += 1
                    stats["failures"].append({"media_id": "?", "error": str(exc)})
                    bar.update(1)
                    continue

                if result == "ok":
                    stats["downloaded"] += 1
                    if item.is_drm:
                        stats["drm_downloaded"] += 1
                    mark_completed(chat_id, item.media_id)
                elif result == "skipped":
                    stats["skipped"] += 1
                    if item.is_drm:
                        stats["drm_skipped"] += 1
                elif result == "drm_skip":
                    stats["drm_skipped"] += 1
                else:
                    stats["failed"] += 1
                    if item.is_drm:
                        stats["drm_failed"] += 1
                    stats["failures"].append({
                        "media_id": item.media_id,
                        "type": item.media_type,
                        "drm": item.is_drm,
                        "error": error,
                    })
                bar.update(1)

        if CONFIG["save_metadata"]:
            self._save_metadata(output_dir, chat, media_items, stats)
        return stats

    async def _download_one(
        self,
        item: MediaItem,
        output_dir: Path,
        user_model: Any,
        want_drm: bool,
        drm_available: bool,
    ) -> tuple[str, str]:
        dest = output_dir / self._build_filename(item)
        if dest.exists() and dest.stat().st_size > 0:
            return "skipped", ""

        if item.is_drm:
            if not want_drm:
                return "drm_skip", "DRM disabilitato (--no-drm)"
            if not drm_available:
                return "drm_skip", "Widevine CDM non configurato (vedi drm_device/)"
            return await self._download_drm_item(item, dest)

        return await self._download_direct_item(item, dest, user_model)

    async def _download_drm_item(
        self, item: MediaItem, dest: Path
    ) -> tuple[str, str]:
        authed = self.session.authed
        drm = authed.drm if authed else None
        if not drm:
            return "drm_skip", "DRM non disponibile"

        for attempt in range(CONFIG["retry_attempts"]):
            try:
                await download_drm_video(
                    drm,
                    authed,
                    item.raw_media,
                    item.message_raw,
                    dest,
                )
                return "ok", ""
            except (DRMDownloadError, Exception) as exc:
                logger.warning(
                    "DRM tentativo %s/%s fallito per %s: %s",
                    attempt + 1,
                    CONFIG["retry_attempts"],
                    item.media_id,
                    exc,
                )
                if attempt + 1 >= CONFIG["retry_attempts"]:
                    return "failed", str(exc)
        return "failed", "DRM download fallito"

    async def _download_direct_item(
        self,
        item: MediaItem,
        dest: Path,
        user_model: Any,
    ) -> tuple[str, str]:
        if not user_model:
            return "failed", "Modello utente mancante per url_picker"

        parsed = url_picker(
            user_model,
            item.raw_media,
            video_quality=CONFIG["video_quality"],
        )
        if not parsed:
            return "failed", "URL media non disponibile"

        url = parsed.geturl()
        for attempt in range(CONFIG["retry_attempts"]):
            try:
                data = await self.session.download_bytes(url)
                if not data:
                    raise RuntimeError("Risposta vuota")
                dest.write_bytes(data)
                return "ok", ""
            except Exception as exc:
                logger.warning(
                    "Tentativo %s/%s fallito per %s: %s",
                    attempt + 1,
                    CONFIG["retry_attempts"],
                    item.media_id,
                    exc,
                )
                if attempt + 1 >= CONFIG["retry_attempts"]:
                    return "failed", str(exc)
        return "failed", "Download fallito"

    def _build_filename(self, item: MediaItem) -> str:
        ts = item.timestamp or datetime.utcnow().isoformat()
        # Windows non ammette ':' nei nomi file (es. 2026-06-12T11:12:12)
        ts_clean = ts.replace("Z", "+00:00").replace(" ", "T")
        try:
            dt = datetime.fromisoformat(ts_clean)
            ts_safe = dt.strftime("%Y%m%d_%H%M%S")
        except ValueError:
            ts_safe = re.sub(r"[^0-9_\-]", "_", ts)[:19]
        ext = EXTENSIONS.get(item.media_type, ".bin")
        return f"{ts_safe}_{item.media_type}_{item.media_id}{ext}"

    def _guess_extension(self, url: str, media_type: str) -> str:
        path = urlparse(url).path
        suffix = Path(path).suffix.lower()
        if suffix and len(suffix) <= 5:
            return suffix
        return EXTENSIONS.get(media_type, ".bin")

    def _save_metadata(
        self,
        output_dir: Path,
        chat: dict[str, Any],
        items: list[MediaItem],
        stats: dict[str, Any],
    ) -> None:
        meta = {
            "chat": {
                "id": chat.get("id"),
                "username": chat.get("username"),
                "name": chat.get("name"),
            },
            "stats": stats,
            "media": [
                {
                    "id": item.media_id,
                    "type": item.media_type,
                    "timestamp": item.timestamp,
                    "message_id": item.message_id,
                    "drm_protected": item.is_drm,
                }
                for item in items
            ],
            "exported_at": datetime.utcnow().isoformat(),
        }
        with (output_dir / "metadata.json").open("w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2, ensure_ascii=False)
