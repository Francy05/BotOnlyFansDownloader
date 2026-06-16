"""Debug end-to-end setup DRM + OnlyFans (non scarica file finali se --dry-run)."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from config import drm_is_configured, resolve_ffmpeg, resolve_mp4decrypt
from downloader import ChatDownloader
from drm_download import DRMDownloadError, format_content_key
from of_session import OFSession


def _ok(msg: str) -> None:
    print(f"  [OK] {msg}")


def _fail(msg: str) -> None:
    print(f"  [FAIL] {msg}")


def _warn(msg: str) -> None:
    print(f"  [WARN] {msg}")


def _info(msg: str) -> None:
    print(f"  [..] {msg}")


async def run_debug(max_chats: int, dry_run: bool) -> int:
    print("=== 1. Strumenti locali ===")
    if drm_is_configured():
        _ok("File CDM presenti in drm_device/")
    else:
        _fail("File CDM mancanti")
        return 1

    mp4 = resolve_mp4decrypt()
    ff = resolve_ffmpeg()
    if mp4 and mp4.is_file():
        _ok(f"mp4decrypt: {mp4}")
    else:
        _fail("mp4decrypt non trovato")
        return 1
    if ff:
        _ok(f"ffmpeg: {ff}")
    else:
        _fail("ffmpeg non trovato")
        return 1

    try:
        from pywidevine.device import Device, DeviceTypes
        from pywidevine.cdm import Cdm
        from config import DRM_PATHS

        device = Device(
            type_=DeviceTypes.ANDROID,
            security_level=3,
            flags={},
            client_id=DRM_PATHS["device_client_blob"].read_bytes(),
            private_key=DRM_PATHS["device_private_key"].read_bytes(),
        )
        cdm = Cdm.from_device(device)
        sid = cdm.open()
        cdm.close(sid)
        _ok("pywidevine: CDM valido")
    except Exception as exc:
        _fail(f"pywidevine: {exc}")
        return 1

    print("\n=== 2. Login OnlyFans ===")
    session = OFSession()
    try:
        await session.connect()
    except Exception as exc:
        _fail(f"Login fallito: {exc}")
        return 1

    if session.drm_enabled:
        _ok("OnlyDRM inizializzato sulla sessione")
    else:
        _fail("OnlyDRM non attivo dopo connect()")
        await session.close()
        return 1

    me = await session.get_me()
    _ok(f"Autenticato come @{me.get('username') or me.get('name')}")

    print(f"\n=== 3. Scansione chat (max {max_chats}) per media DRM ===")
    chats = await session.get_chats(max_pages=1)
    downloader = ChatDownloader(session)
    drm_candidates: list[tuple[dict, dict, dict]] = []
    scanned = 0

    for chat in chats[:max_chats]:
        scanned += 1
        username = chat.get("username", "?")
        try:
            messages = await session.get_chat_messages(chat, max_pages=2)
        except Exception as exc:
            _warn(f"@{username}: messaggi non leggibili ({exc})")
            continue

        items = downloader.extract_media_from_messages(messages, "video")
        drm_items = [i for i in items if i.is_drm]
        plain_items = [i for i in items if not i.is_drm and i.media_type == "video"]
        _info(
            f"@{username}: {len(messages)} msg, "
            f"{len(drm_items)} video DRM, {len(plain_items)} video normali"
        )
        for item in drm_items:
            drm_candidates.append((chat, item.message_raw, item.raw_media))

    if not drm_candidates:
        _warn("Nessun video DRM trovato nelle chat scansionate.")
        _warn("Il setup e' OK, ma non c'e' contenuto DRM da testare in quelle chat.")
        await session.close()
        return 0

    chat, message_raw, media_raw = drm_candidates[0]
    media_id = media_raw.get("id")
    print(f"\n=== 4. Test pipeline DRM (media_id={media_id}) ===")
    drm = session.authed.drm

    try:
        _info("Scarico manifest DASH (MPD)...")
        mpd = await drm.get_mpd(media_raw)
        _ok("MPD ricevuto")

        _info("Estraggo PSSH...")
        pssh = await drm.get_pssh(mpd)
        if not pssh:
            _fail("PSSH assente nel MPD")
            await session.close()
            return 1
        _ok(f"PSSH trovato ({len(pssh)} chars)")

        _info("Richiedo licenza Widevine a OnlyFans...")
        licence = await drm.get_license(message_raw, media_raw, pssh)
        _ok(f"Licenza ricevuta ({len(licence)} bytes)")

        _info("Estraggo chiavi CONTENT...")
        keys = await drm.get_keys(licence)
        key_str = format_content_key(keys)
        _ok(f"Chiave ottenuta: {key_str[:16]}... (troncata)")

        video_url = drm.get_video_url(mpd, media_raw)
        audio_url = drm.get_audio_url(mpd, media_raw)
        _ok("URL segmenti video/audio risolti")

        if dry_run:
            _ok("Dry-run: licenza OK — download/decrypt non eseguito")
        else:
            out_dir = Path("downloads") / "_drm_debug"
            out_dir.mkdir(parents=True, exist_ok=True)
            dest = out_dir / f"debug_{media_id}.mp4"
            _info(f"Download completo verso {dest}...")
            from drm_download import download_drm_video

            await download_drm_video(
                drm, session.authed, media_raw, message_raw, dest
            )
            size_mb = dest.stat().st_size / (1024 * 1024)
            _ok(f"File scaricato: {dest} ({size_mb:.1f} MB)")

    except DRMDownloadError as exc:
        _fail(f"Pipeline DRM: {exc}")
        await session.close()
        return 1
    except Exception as exc:
        _fail(f"Errore inatteso: {type(exc).__name__}: {exc}")
        await session.close()
        return 1

    print("\n=== ESITO: setup DRM funzionante end-to-end ===")
    await session.close()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Debug DRM OnlyFans")
    parser.add_argument("--max-chats", type=int, default=5)
    parser.add_argument(
        "--download",
        action="store_true",
        help="Scarica davvero 1 video DRM di test (default: solo dry-run licenza)",
    )
    args = parser.parse_args()
    code = asyncio.run(run_debug(args.max_chats, dry_run=not args.download))
    sys.exit(code)


if __name__ == "__main__":
    main()
