"""Interfaccia CLI con click e rich."""

from __future__ import annotations

import asyncio
import re
import signal
import sys
from typing import Any

import click

from auth import AuthError, interactive_login, load_auth
from config import AUTH_FILE
from downloader import ChatDownloader, DownloadInterrupted
from of_session import OFSession, SessionError, run_async, run_with_session_sync

import cli_ui as ui


def _safe_text(text: str, max_len: int = 40) -> str:
    """Rimuove HTML/emoji per evitare errori encoding su Windows."""
    cleaned = re.sub(r"<[^>]+>", "", text or "")
    cleaned = cleaned.replace("\n", " ").strip()
    try:
        cleaned.encode(sys.stdout.encoding or "utf-8")
    except (UnicodeEncodeError, LookupError):
        cleaned = cleaned.encode("ascii", errors="ignore").decode("ascii")
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 1] + "…"
    return cleaned


def _print_chats(
    chats: list[dict[str, Any]],
    video_counts: dict[str, tuple[int, int]] | None = None,
    refresh_tick: int = 0,
) -> None:
    ui.print_chats_table(
        chats,
        format_time=ui.format_relative_time,
        safe_text=_safe_text,
        video_counts=video_counts,
        refresh_tick=refresh_tick,
    )


async def _scan_video_drm_counts(
    session: OFSession,
    chats: list[dict[str, Any]],
) -> dict[str, tuple[int, int]]:
    """Per ogni chat: (video totali, video DRM) negli ultimi messaggi."""
    downloader = ChatDownloader(session)
    counts: dict[str, tuple[int, int]] = {}
    for chat in chats:
        chat_id = str(chat["id"])
        try:
            messages = await session.get_chat_messages(chat, max_pages=2)
            items = downloader.extract_media_from_messages(messages, "video")
            drm = sum(1 for item in items if item.is_drm)
            counts[chat_id] = (len(items), drm)
        except Exception:
            counts[chat_id] = (0, 0)
    return counts


async def _load_chats_for_picker(
    session: OFSession,
    media_type: str | None,
    *,
    skip_video_scan: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, tuple[int, int]] | None]:
    chats = await session.get_chats()
    counts = None
    if media_type == "video" and chats and not skip_video_scan:
        ui.print_info("Scansione video/DRM nelle chat...")
        counts = await _scan_video_drm_counts(session, chats)
    return chats, counts


def _pick_targets(
    chat_list: list[dict[str, Any]],
    *,
    chat_index: int | None,
    download_all: bool,
    media_type: str | None,
    video_counts: dict[str, tuple[int, int]] | None,
) -> list[dict[str, Any]] | None:
    if download_all:
        return chat_list
    if chat_index is not None:
        return [_select_chat(chat_list, chat_index)]

    ui.print_rule("Scegli chat")
    _print_chats(chat_list, video_counts=video_counts)
    choice = ui.prompt_chat_index(
        len(chat_list),
        video_mode=(media_type == "video"),
    )
    if choice is None:
        ui.print_info("Annullato.")
        return None
    return [_select_chat(chat_list, choice)]


def _select_chat(chats: list[dict[str, Any]], index: int) -> dict[str, Any]:
    if index < 1 or index > len(chats):
        raise click.BadParameter(f"Indice chat non valido: {index} (1-{len(chats)})")
    return chats[index - 1]


INTERACTIVE_MEDIA_FILTER: list[str] = ["image", "video"]


async def _run_chat_downloads(
    session: OFSession,
    downloader: ChatDownloader,
    targets: list[dict[str, Any]],
    media_filter: str | list[str] | None,
    *,
    no_drm: bool = False,
) -> None:
    ui.print_drm_badge(session.drm_enabled)

    for chat in targets:
        username = chat.get("username", "unknown")
        output_dir = downloader.get_output_dir(chat)
        ui.print_download_header(username, str(output_dir))

        messages = await session.get_chat_messages(chat)
        preview_items = downloader.extract_media_from_messages(messages, media_filter)
        drm_count = sum(1 for item in preview_items if item.is_drm)
        by_type: dict[str, int] = {}
        for item in preview_items:
            by_type[item.media_type] = by_type.get(item.media_type, 0) + 1

        ui.print_media_scan(
            len(preview_items),
            by_type,
            drm_count,
            drm_enabled=session.drm_enabled,
            no_drm=no_drm,
        )

        stats = await downloader.download_chat_async(
            chat,
            media_filter=media_filter,
            messages=messages,
            download_drm=not no_drm,
        )
        ui.print_download_stats(stats)


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx: click.Context) -> None:
    """OF Chat Downloader - scarica media dalle chat OnlyFans."""
    if ctx.invoked_subcommand is None:
        ctx.invoke(interactive_menu)


def _local_auth_ready() -> tuple[bool, str]:
    """True se auth.json esiste ed e' compilato (senza chiamata API)."""
    try:
        load_auth()
        return True, ""
    except AuthError as exc:
        return False, str(exc)


def _run_login_flow(auth_path: str | None = None) -> None:
    """Flusso login senza ristampare il banner."""
    from pathlib import Path

    path = Path(auth_path) if auth_path else AUTH_FILE
    ui.print_rule("Login")
    ui.print_info("Inserisci i valori da DevTools (Network -> XHR).")

    auth = interactive_login(path)
    session: OFSession | None = None

    async def _verify() -> dict:
        nonlocal session
        session = OFSession()
        await session.connect(auth=auth)
        return await session.get_me()

    try:
        with ui.loading_status("Verifica credenziali..."):
            profile = run_async(_verify())
        username = profile.get("username") or profile.get("name")
        ui.print_success(f"Autenticato come [bold]@{username}[/]")
        if session:
            ui.print_drm_badge(session.drm_enabled)
    except AuthError as exc:
        ui.print_error(str(exc), title="Verifica fallita")
    finally:
        if session and session.authed:
            run_async(session.close())


def _run_chat_session() -> None:
    """Sezione chat: scegli creator e scarica (richiede auth valida)."""
    downloader_holder: list[ChatDownloader] = []

    def _on_sigint(*_):
        if downloader_holder:
            downloader_holder[0].interrupt()

    try:
        signal.signal(signal.SIGINT, _on_sigint)
    except ValueError:
        pass

    async def _interactive_loop(session: OFSession) -> None:
        with ui.loading_status("Connessione in corso..."):
            profile = await session.get_me()
            chat_list = await session.get_chats()

        username = profile.get("username") or profile.get("name")
        if not chat_list:
            ui.print_empty_chats()
            return

        downloader = ChatDownloader(session)
        downloader_holder.append(downloader)
        refresh_tick = 0

        while True:
            while True:
                ui.print_chat_picker_screen(
                    username,
                    chat_list,
                    refresh_tick,
                    format_time=ui.format_relative_time,
                    safe_text=_safe_text,
                    clear_before=True,
                )
                choice, timed_out = await asyncio.to_thread(
                    ui.prompt_interactive_chat_timed,
                    len(chat_list),
                    ui.CHAT_REFRESH_SECONDS,
                )
                if timed_out:
                    with ui.loading_status("Aggiornamento chat..."):
                        chat_list = await session.get_chats()
                    refresh_tick = (refresh_tick + 1) % 3
                    continue
                break

            if choice is None:
                ui.print_info("Ritorno al menu principale.")
                break

            chat = _select_chat(chat_list, choice)
            ui.print_rule(f"Chat @{chat.get('username', 'unknown')}")

            try:
                await _run_chat_downloads(
                    session,
                    downloader,
                    [chat],
                    INTERACTIVE_MEDIA_FILTER,
                )
            except DownloadInterrupted:
                ui.print_warning(
                    "Download interrotto. Lo stato e' salvato in download_state.json.",
                    title="Interrotto",
                )
                break

            refresh_tick = 0
            if not ui.prompt_continue_download():
                ui.print_info("Ritorno al menu principale.")
                break

    try:
        run_with_session_sync(_interactive_loop)
    except AuthError as exc:
        ui.print_auth_required(str(exc))
    except SessionError as exc:
        ui.print_error(str(exc), title="API")
    except KeyboardInterrupt:
        ui.print_interrupted()


@cli.command()
@click.option("--file", "auth_path", type=click.Path(), default=str(AUTH_FILE))
def login(auth_path: str) -> None:
    """Configura autenticazione (cookie, user-agent, x-bc)."""
    ui.print_banner()
    _run_login_flow(auth_path)


@cli.command()
@click.option(
    "--all-pages",
    is_flag=True,
    help="Carica tutte le chat (può richiedere diversi minuti)",
)
def chats(all_pages: bool) -> None:
    """Elenca le chat disponibili."""
    ui.print_banner()
    max_pages = 0 if all_pages else None
    try:
        with ui.loading_status("Caricamento chat..."):
            chat_list = run_with_session_sync(
                lambda session: session.get_chats(max_pages=max_pages)
            )
    except KeyboardInterrupt:
        ui.print_interrupted()
        sys.exit(130)
    except AuthError as exc:
        ui.print_error(str(exc), title="Auth")
        sys.exit(1)
    except SessionError as exc:
        ui.print_error(str(exc), title="API")
        sys.exit(1)

    if not chat_list:
        ui.print_empty_chats()
        return
    _print_chats(chat_list)


@cli.command()
def drm_status() -> None:
    """Mostra stato configurazione Widevine / DRM."""
    ui.print_banner()
    ui.print_drm_config_panel()


@cli.command()
@click.option("--chat", "chat_index", type=int, default=None, help="Indice chat (1-based)")
@click.option("--all", "download_all", is_flag=True, help="Scarica da tutte le chat")
@click.option(
    "--type",
    "media_type",
    type=click.Choice(["image", "video", "gif", "audio"], case_sensitive=False),
    default=None,
    help="Filtra per tipo media",
)
@click.option(
    "--no-drm",
    is_flag=True,
    help="Non scaricare video protetti da Widevine",
)
def download(
    chat_index: int | None,
    download_all: bool,
    media_type: str | None,
    no_drm: bool,
) -> None:
    """Scarica media da una o tutte le chat."""
    ui.print_banner()
    downloader_holder: list[ChatDownloader] = []

    def _on_sigint(*_):
        if downloader_holder:
            downloader_holder[0].interrupt()

    try:
        signal.signal(signal.SIGINT, _on_sigint)
    except ValueError:
        pass

    async def _load_chats(session: OFSession) -> tuple[list, dict | None]:
        return await _load_chats_for_picker(
            session,
            media_type,
            skip_video_scan=(chat_index is not None or download_all),
        )

    try:
        with ui.loading_status("Caricamento chat..."):
            chat_list, video_counts = run_with_session_sync(_load_chats)
    except AuthError as exc:
        ui.print_error(str(exc), title="Auth")
        sys.exit(1)
    except SessionError as exc:
        ui.print_error(str(exc), title="API")
        sys.exit(1)

    if not chat_list:
        ui.print_empty_chats()
        return

    targets = _pick_targets(
        chat_list,
        chat_index=chat_index,
        download_all=download_all,
        media_type=media_type,
        video_counts=video_counts,
    )
    if not targets:
        return

    async def _run_downloads(session: OFSession) -> None:
        downloader = ChatDownloader(session)
        downloader_holder.append(downloader)
        await _run_chat_downloads(
            session,
            downloader,
            targets,
            media_type,
            no_drm=no_drm,
        )

    try:
        run_with_session_sync(_run_downloads)
    except KeyboardInterrupt:
        ui.print_interrupted()
        sys.exit(130)
    except DownloadInterrupted:
        ui.print_warning(
            "Download interrotto. Lo stato e' salvato in download_state.json.",
            title="Interrotto",
        )
        sys.exit(130)
    except AuthError as exc:
        ui.print_error(str(exc), title="Auth")
        sys.exit(1)
    except SessionError as exc:
        ui.print_error(str(exc), title="API")
        sys.exit(1)


@cli.command(name="interactive")
def interactive_menu() -> None:
    """Menu principale (default senza argomenti)."""
    ui.print_banner()

    try:
        while True:
            auth_ready, auth_hint = _local_auth_ready()
            if auth_hint:
                auth_hint = auth_hint.replace("\n", " ").strip()
            ui.print_main_menu(auth_ready=auth_ready, auth_hint=auth_hint)
            choice = ui.prompt_main_menu_choice(auth_ready=auth_ready)
            if choice is None or choice == "0":
                ui.print_info("Uscita.")
                break

            if choice == "1":
                _run_login_flow()
                ui.prompt_return_main_menu()
            elif choice == "2":
                ui.print_rule("DRM Status")
                ui.print_drm_config_panel()
                ui.prompt_return_main_menu()
            elif choice == "3":
                _run_chat_session()
                ui.prompt_return_main_menu()
    except KeyboardInterrupt:
        ui.print_interrupted()
        sys.exit(130)
