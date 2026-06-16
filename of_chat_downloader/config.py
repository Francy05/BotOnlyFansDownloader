"""Configurazione globale OF Chat Downloader."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AUTH_FILE = BASE_DIR / "auth.json"
STATE_FILE = BASE_DIR / "download_state.json"
DRM_DEVICE_DIR = BASE_DIR / "drm_device"

CONFIG = {
    "download_path": "./downloads",
    "max_workers": 3,
    "timeout": 60,
    "retry_attempts": 3,
    "save_metadata": True,
    "chats_limit": 50,
    "chats_max_pages": 1,
    "messages_limit": 100,
    "messages_max_pages": 0,
    "rate_limit_base_delay": 2,
    "rate_limit_max_delay": 60,
    "video_quality": "source",
    "download_drm": True,
    "drm_download_timeout": 600,
    "drm_chunk_size": 1048576,
}

DRM_PATHS = {
    "device_client_blob": DRM_DEVICE_DIR / "device_client_id_blob",
    "device_private_key": DRM_DEVICE_DIR / "device_private_key",
    "mp4decrypt": DRM_DEVICE_DIR / "mp4decrypt.exe",
    "mp4decrypt_unix": DRM_DEVICE_DIR / "mp4decrypt",
}

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def resolve_download_path() -> Path:
    path = Path(CONFIG["download_path"])
    return path if path.is_absolute() else (BASE_DIR / path).resolve()


def drm_is_configured() -> bool:
    """True se i file Widevine CDM sono presenti."""
    return (
        DRM_PATHS["device_client_blob"].is_file()
        and DRM_PATHS["device_private_key"].is_file()
    )


def resolve_mp4decrypt() -> Path | None:
    """Cerca mp4decrypt in drm_device/ o nel PATH."""
    import shutil
    import sys

    candidates = [DRM_PATHS["mp4decrypt"], DRM_PATHS["mp4decrypt_unix"]]
    if sys.platform != "win32":
        candidates.reverse()
    for path in candidates:
        if path.is_file():
            return path
    found = shutil.which("mp4decrypt")
    return Path(found) if found else None


def resolve_ffmpeg() -> str | None:
    import shutil

    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def build_ultima_config():
    """Config UltimaScraperAPI con percorsi DRM."""
    from ultima_scraper_api.config import UltimaScraperAPIConfig

    config = UltimaScraperAPIConfig()
    config.settings.network.max_threads = CONFIG["max_workers"]
    if drm_is_configured():
        config.settings.drm.device_client_blob_filepath = DRM_PATHS[
            "device_client_blob"
        ]
        config.settings.drm.device_private_key_filepath = DRM_PATHS[
            "device_private_key"
        ]
    return config
