"""Download e decifratura video DRM Widevine (OnlyFans)."""

from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path
from typing import Any

import aiohttp
from ultima_scraper_api.apis.onlyfans.classes.only_drm import OnlyDRM

from config import CONFIG, resolve_ffmpeg, resolve_mp4decrypt

logger = logging.getLogger(__name__)


class DRMDownloadError(Exception):
    """Errore durante download/decifratura DRM."""


def format_content_key(keys: list[Any]) -> str:
    """Converte chiavi pywidevine in formato mp4decrypt kid:key."""
    for key in keys:
        key_type = getattr(key, "type", None)
        if key_type == "CONTENT" or str(key_type).endswith("CONTENT"):
            return f"{key.kid.hex}:{key.key.hex()}"
    if keys:
        key = keys[0]
        return f"{key.kid.hex}:{key.key.hex()}"
    raise DRMDownloadError("Nessuna chiave CONTENT nel license response")


def _parse_cookie_header(cookie_str: str) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for part in cookie_str.split(";"):
        part = part.strip()
        if "=" in part:
            key, value = part.split("=", 1)
            cookies[key.strip()] = value.strip()
    return cookies


def _user_agent_from_authed(authed: Any) -> str:
    try:
        return authed.get_auth_details().user_agent
    except Exception:
        return (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )


async def _download_encrypted_segment(
    url: str,
    dest: Path,
    cookies: str,
    user_agent: str,
    label: str = "segmento",
) -> None:
    """
    Scarica file cifrato grande con chunk + retry.
    Evita timeout sock_read=60s di UltimaScraperAPI su file ~15-50 MB.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_suffix(dest.suffix + ".part")
    timeout = aiohttp.ClientTimeout(
        total=CONFIG["drm_download_timeout"],
        connect=30,
        sock_connect=30,
        sock_read=CONFIG["drm_download_timeout"],
    )
    headers = {
        "User-Agent": user_agent,
        "Accept": "*/*",
        "Connection": "keep-alive",
    }
    cookie_jar = _parse_cookie_header(cookies)
    chunk_size = CONFIG["drm_chunk_size"]
    retries = CONFIG["retry_attempts"]
    last_error: Exception | None = None

    for attempt in range(1, retries + 1):
        partial.unlink(missing_ok=True)
        try:
            async with aiohttp.ClientSession(
                timeout=timeout,
                cookies=cookie_jar,
            ) as session:
                async with session.get(url, headers=headers) as resp:
                    resp.raise_for_status()
                    expected = resp.content_length
                    received = 0
                    with partial.open("wb") as fh:
                        async for chunk in resp.content.iter_chunked(chunk_size):
                            if not chunk:
                                continue
                            fh.write(chunk)
                            received += len(chunk)

            if expected is not None and received < expected:
                raise DRMDownloadError(
                    f"{label}: incompleto ({received}/{expected} bytes)"
                )
            if received == 0:
                raise DRMDownloadError(f"{label}: risposta vuota")

            partial.replace(dest)
            logger.info("%s scaricato (%s bytes)", label, received)
            return

        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as exc:
            last_error = exc
            partial.unlink(missing_ok=True)
            logger.warning(
                "%s tentativo %s/%s fallito: %s",
                label,
                attempt,
                retries,
                exc,
            )
            if attempt < retries:
                await asyncio.sleep(CONFIG["rate_limit_base_delay"] * attempt)

    raise DRMDownloadError(
        f"Download {label} fallito dopo {retries} tentativi: {last_error}"
    )


async def download_drm_video(
    drm: OnlyDRM,
    authed: Any,
    media_item: dict[str, Any],
    message_item: dict[str, Any],
    dest: Path,
    mp4decrypt_path: Path | None = None,
) -> Path:
    """
    Scarica video DRM: MPD → licenza Widevine → segmenti → decrypt → merge MP4.
    Basato su UltimaScraperAPI OnlyDRM.
    """
    mp4decrypt = mp4decrypt_path or resolve_mp4decrypt()
    if not mp4decrypt:
        raise DRMDownloadError(
            "mp4decrypt non trovato. Metti l'eseguibile in drm_device/ "
            "(Bento4) o nel PATH."
        )

    ffmpeg = resolve_ffmpeg()
    if not ffmpeg:
        raise DRMDownloadError("ffmpeg non trovato (richiesto per unire audio/video DRM)")

    work_dir = dest.parent
    work_dir.mkdir(parents=True, exist_ok=True)
    stem = dest.stem

    mpd = await drm.get_mpd(media_item)
    pssh = await drm.get_pssh(mpd)
    if not pssh:
        raise DRMDownloadError("PSSH non trovato nel manifest DASH")

    licence = await drm.get_license(message_item, media_item, pssh)
    keys = await drm.get_keys(licence)
    key_str = format_content_key(keys)

    video_url = drm.get_video_url(mpd, media_item)
    audio_url = drm.get_audio_url(mpd, media_item)
    cookies = await drm.get_signature(media_item)
    user_agent = _user_agent_from_authed(authed)

    enc_video = work_dir / f"{stem}.video.enc"
    enc_audio = work_dir / f"{stem}.audio.enc"

    await _download_encrypted_segment(
        video_url, enc_video, cookies, user_agent, label="video cifrato"
    )
    await _download_encrypted_segment(
        audio_url, enc_audio, cookies, user_agent, label="audio cifrato"
    )

    dec_video = _decrypt_file(mp4decrypt, enc_video, key_str, work_dir)
    dec_audio = _decrypt_file(mp4decrypt, enc_audio, key_str, work_dir)

    _merge_av(ffmpeg, dec_video, dec_audio, dest)

    for temp in (enc_video, enc_audio, dec_video, dec_audio):
        temp.unlink(missing_ok=True)

    if not dest.exists() or dest.stat().st_size == 0:
        raise DRMDownloadError("File MP4 finale vuoto o assente")

    return dest


def _decrypt_file(
    mp4decrypt: Path,
    source: Path,
    key: str,
    work_dir: Path,
) -> Path:
    output = work_dir / source.name.replace(".enc", ".dec")
    if output.exists() and output.stat().st_size > 0:
        return output

    partial = Path(f"{output}.part")
    cmd = [
        str(mp4decrypt),
        str(source),
        str(partial),
        "--key",
        key,
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=CONFIG["drm_download_timeout"],
    )
    if result.returncode != 0 or not partial.exists():
        stderr = (result.stderr or result.stdout or "").strip()
        raise DRMDownloadError(f"mp4decrypt fallito: {stderr or result.returncode}")

    partial.replace(output)
    return output


def _merge_av(ffmpeg: str, video: Path, audio: Path, dest: Path) -> None:
    """Unisce tracce DASH preservando il bitstream (fix aspect in fase Telegram)."""
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(video),
        "-i",
        str(audio),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        str(dest),
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=CONFIG["drm_download_timeout"],
    )
    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        raise DRMDownloadError(f"ffmpeg merge fallito: {stderr or result.returncode}")
