"""Preparazione video per Telegram (aspect ratio + compressione)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from bot_config import OF_DOWNLOADER_DIR, TELEGRAM_MAX_UPLOAD_BYTES

if str(OF_DOWNLOADER_DIR) not in sys.path:
    sys.path.insert(0, str(OF_DOWNLOADER_DIR))

from config import resolve_ffmpeg  # noqa: E402

logger = logging.getLogger(__name__)

# Suffisso cache: incrementare se cambia la pipeline di normalizzazione
_TG_CACHE_SUFFIX = "_tg_v3.mp4"

_COMPRESS_CRF = [
    ("26", 1280),
    ("28", 960),
    ("30", 854),
    ("32", 640),
]


@dataclass
class VideoStreamInfo:
    width: int = 0
    height: int = 0
    sar: str = "1:1"
    dar: str = ""
    rotation: int = 0
    display_width: int = 0
    display_height: int = 0

    def __post_init__(self) -> None:
        if self.display_width <= 0 or self.display_height <= 0:
            self.display_width, self.display_height = self._calc_display_size()

    def _calc_display_size(self) -> tuple[int, int]:
        w, h = self.width, self.height
        if w <= 0 or h <= 0:
            return 0, 0
        sar = parse_fraction(self.sar)
        dw = max(1, int(round(w * sar)))
        dh = h
        if _normalized_rotation(self.rotation) in (90, 270):
            dw, dh = dh, dw
        return dw, dh


def parse_fraction(value: str) -> float:
    value = (value or "").strip()
    if not value or value.upper() == "N/A":
        return 1.0
    for sep in ("/", ":"):
        if sep in value:
            num, den = value.split(sep, 1)
            try:
                return float(num) / float(den)
            except (ValueError, ZeroDivisionError):
                return 1.0
    try:
        return float(value)
    except ValueError:
        return 1.0


def _normalized_rotation(rotation: int) -> int:
    r = rotation % 360
    return r + 360 if r < 0 else r


def resolve_ffprobe(ffmpeg: str | None = None) -> str | None:
    ffmpeg = ffmpeg or resolve_ffmpeg()
    if not ffmpeg:
        return None
    parent = Path(ffmpeg).parent
    for name in ("ffprobe.exe", "ffprobe"):
        candidate = parent / name
        if candidate.is_file():
            return str(candidate)
    return shutil.which("ffprobe")


async def _run_cmd(cmd: list[str]) -> tuple[int, str, str]:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    return (
        proc.returncode or 0,
        stdout.decode("utf-8", errors="replace"),
        stderr.decode("utf-8", errors="replace"),
    )


def _parse_ffmpeg_stderr(text: str, info: VideoStreamInfo) -> VideoStreamInfo:
    video_match = re.search(r"Video:.*?(?P<w>\d{2,5})x(?P<h>\d{2,5})", text)
    if video_match:
        info.width = int(video_match.group("w"))
        info.height = int(video_match.group("h"))

    sar_match = re.search(r"SAR\s+(?P<sar>[\d:]+(?:/[\d:]+)?)", text)
    if sar_match:
        info.sar = sar_match.group("sar")

    dar_match = re.search(r"DAR\s+(?P<dar>[\d:]+(?:/[\d:]+)?)", text)
    if dar_match:
        info.dar = dar_match.group("dar")

    rotate_match = re.search(r"rotate\s*:\s*(?P<r>-?\d+)", text, re.I)
    if rotate_match:
        info.rotation = int(rotate_match.group("r"))

    matrix_match = re.search(
        r"displaymatrix: rotation of (?P<r>-?\d+(?:\.\d+)?)\s*degrees",
        text,
        re.I,
    )
    if matrix_match:
        info.rotation = int(float(matrix_match.group("r")))

    info.__post_init__()
    return info


async def probe_video(path: Path) -> VideoStreamInfo:
    """Legge dimensioni, SAR, DAR e rotazione (incluso Display Matrix)."""
    ffmpeg = resolve_ffmpeg()
    ffprobe = resolve_ffprobe(ffmpeg)
    info = VideoStreamInfo()

    if ffprobe:
        code, stdout, _stderr = await _run_cmd(
            [
                ffprobe,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_streams",
                "-show_format",
                str(path),
            ]
        )
        if code == 0 and stdout.strip():
            try:
                data = json.loads(stdout)
                for stream in data.get("streams", []):
                    if stream.get("codec_type") != "video":
                        continue
                    info.width = int(stream.get("width") or 0)
                    info.height = int(stream.get("height") or 0)
                    info.sar = stream.get("sample_aspect_ratio") or "1:1"
                    info.dar = stream.get("display_aspect_ratio") or ""
                    tags = stream.get("tags") or {}
                    if "rotate" in tags:
                        info.rotation = int(tags["rotate"])
                    for side in stream.get("side_data_list") or []:
                        if side.get("side_data_type") == "Display Matrix":
                            if "rotation" in side:
                                info.rotation = int(side["rotation"])
                    break
            except (json.JSONDecodeError, ValueError, TypeError):
                pass

    if ffmpeg and (info.width <= 0 or info.rotation == 0):
        code, _, stderr = await _run_cmd(
            [ffmpeg, "-hide_banner", "-i", str(path), "-f", "null", "-"]
        )
        if code in (0, 1) and (
            info.width <= 0 or "displaymatrix" in stderr.lower()
        ):
            info = _parse_ffmpeg_stderr(stderr, info)

    info.__post_init__()
    return info


def needs_transpose(info: VideoStreamInfo) -> bool:
    """
    True se i pixel vanno ruotati per Telegram.
    Es. 1920x1080 + rotate 90 → sì.
    Es. 1080x1920 già verticale → no (evita doppia rotazione).
    """
    rot = _normalized_rotation(info.rotation)
    if rot == 0:
        return False
    if rot == 180:
        return True
    if rot in (90, 270):
        return info.width > info.height
    return False


def needs_sar_fixup(info: VideoStreamInfo) -> bool:
    return abs(parse_fraction(info.sar) - 1.0) > 0.01


def needs_rotation_metadata_strip(info: VideoStreamInfo) -> bool:
    """Pixel già corretti ma metadati rotate/matrix che Telegram ignora o interpreta male."""
    return info.rotation != 0 and not needs_transpose(info)


def needs_telegram_fixup(info: VideoStreamInfo) -> bool:
    return (
        needs_transpose(info)
        or needs_sar_fixup(info)
        or needs_rotation_metadata_strip(info)
    )


def _rotation_filter(rotation: int) -> str | None:
    r = _normalized_rotation(rotation)
    if r == 0:
        return None
    if r == 90:
        return "transpose=1"
    if r == 270:
        return "transpose=2"
    if r == 180:
        return "transpose=2,transpose=2"
    return None


def _sar_filter(sar: str) -> str | None:
    ratio = parse_fraction(sar)
    if abs(ratio - 1.0) < 0.01:
        return None
    return f"scale=iw*{ratio}:ih:force_divisible_by=2"


def _build_fixup_vf(src: VideoStreamInfo, *, max_edge: int | None = None) -> tuple[str, bool]:
    """Solo correzioni aspect/rotazione; scale opzionale per compressione."""
    parts: list[str] = []
    manual_rotate = False

    sar_f = _sar_filter(src.sar)
    if sar_f:
        parts.append(sar_f)

    if needs_transpose(src):
        rot_f = _rotation_filter(src.rotation)
        if rot_f:
            parts.append(rot_f)
            manual_rotate = True

    if max_edge:
        parts.append(
            f"scale={max_edge}:{max_edge}:force_original_aspect_ratio=decrease:"
            f"force_divisible_by=2"
        )

    parts.append("setsar=1")
    parts.append("format=yuv420p")
    return ",".join(parts), manual_rotate


def _tg_cache_path(source: Path) -> Path:
    return source.with_name(f"{source.stem}{_TG_CACHE_SUFFIX}")


async def _encode(
    source: Path,
    dest: Path,
    src_info: VideoStreamInfo,
    *,
    max_edge: int | None = None,
    crf: str = "18",
    strip_rotation_only: bool = False,
) -> VideoStreamInfo:
    ffmpeg = resolve_ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg non trovato")

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        dest.unlink()

    vf, manual_rotate = _build_fixup_vf(src_info, max_edge=max_edge)
    cmd: list[str] = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
    ]
    if manual_rotate or strip_rotation_only:
        cmd.append("-noautorotate")
    cmd.extend(
        [
            "-i",
            str(source),
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            crf,
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-movflags",
            "+faststart",
        ]
    )
    if manual_rotate or strip_rotation_only or src_info.rotation:
        cmd.extend(["-metadata:s:v:0", "rotate=0"])
    cmd.append(str(dest))

    logger.info(
        "ffmpeg %s → %s | coded=%sx%s rot=%s sar=%s vf=%s",
        source.name,
        dest.name,
        src_info.width,
        src_info.height,
        src_info.rotation,
        src_info.sar,
        vf,
    )

    code, _, stderr = await _run_cmd(cmd)
    if code != 0 or not dest.is_file():
        raise RuntimeError(stderr[-800:] if stderr else f"ffmpeg exit {code}")

    return await probe_video(dest)


def _cache_valid(source: Path, dest: Path, max_bytes: int) -> bool:
    if not dest.is_file() or dest.stat().st_size == 0:
        return False
    if dest.stat().st_mtime < source.stat().st_mtime:
        return False
    return dest.stat().st_size <= max_bytes


@dataclass
class PreparedVideo:
    path: Path
    caption_note: str
    """Se True, non passare width/height a send_video (Telegram legge dal file)."""
    send_as_is: bool = True


async def prepare_for_telegram(source: Path) -> tuple[Path, str]:
    prepared = await prepare_video_for_send(source)
    return prepared.path, prepared.caption_note


async def prepare_video_for_send(source: Path) -> PreparedVideo:
    """
    Il file scaricato è già corretto in locale.
    Telegram però non rispetta rotate/SAR: correggiamo solo quando serve.
    Se il file è già OK (orizzontale o verticale), lo inviamo senza modifiche.
    """
    if not source.is_file():
        raise FileNotFoundError(f"File non trovato: {source}")

    src_info = await probe_video(source)
    dest = _tg_cache_path(source)
    size = source.stat().st_size
    needs_compress = size > TELEGRAM_MAX_UPLOAD_BYTES
    needs_fixup = needs_telegram_fixup(src_info)

    logger.info(
        "Analisi %s: stream=%sx%s SAR=%s rot=%s display=%sx%s "
        "fixup=%s compress=%s (%.1f MB)",
        source.name,
        src_info.width,
        src_info.height,
        src_info.sar,
        src_info.rotation,
        src_info.display_width,
        src_info.display_height,
        needs_fixup,
        needs_compress,
        size / (1024 * 1024),
    )

    if not needs_fixup and not needs_compress:
        logger.info("Invio diretto (file già compatibile Telegram): %s", source.name)
        return PreparedVideo(path=source, caption_note="", send_as_is=True)

    if _cache_valid(source, dest, TELEGRAM_MAX_UPLOAD_BYTES):
        logger.info("Cache Telegram valida: %s", dest.name)
        return PreparedVideo(
            path=dest,
            caption_note=" (versione Telegram)",
            send_as_is=True,
        )

    if dest.exists():
        dest.unlink()

    last_error = ""
    if needs_compress:
        for crf, max_edge in _COMPRESS_CRF:
            try:
                await _encode(
                    source,
                    dest,
                    src_info,
                    max_edge=max_edge,
                    crf=crf,
                )
            except Exception as exc:
                last_error = str(exc)
                continue
            if dest.stat().st_size <= TELEGRAM_MAX_UPLOAD_BYTES:
                note = f" (ottimizzato per Telegram, da {size / (1024 * 1024):.0f} MB)"
                return PreparedVideo(path=dest, caption_note=note, send_as_is=True)
        raise RuntimeError(
            "Video troppo grande anche dopo compressione. "
            "Usa TELEGRAM_LOCAL_API_URL per file fino a 2 GB. "
            f"{last_error[:200]}"
        )

    if needs_rotation_metadata_strip(src_info):
        await _encode(
            source,
            dest,
            src_info,
            crf="18",
            strip_rotation_only=True,
        )
        return PreparedVideo(
            path=dest,
            caption_note=" (metadati rotazione ripuliti per Telegram)",
            send_as_is=True,
        )

    await _encode(source, dest, src_info, crf="18")
    out = await probe_video(dest)
    logger.info("Corretto per Telegram: %s → %sx%s", dest.name, out.width, out.height)
    return PreparedVideo(
        path=dest,
        caption_note=" (corretto aspect ratio per Telegram)",
        send_as_is=True,
    )


def compression_needed(path: Path) -> bool:
    return path.is_file() and path.stat().st_size > TELEGRAM_MAX_UPLOAD_BYTES
