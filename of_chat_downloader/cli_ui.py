"""Componenti grafici CLI — tema hacker/checker (solo presentazione)."""

from __future__ import annotations

import sys
from datetime import datetime
from typing import Any

from rich import box
from rich.align import Align
from rich.console import Console, Group
from rich.panel import Panel
from rich.status import Status
from rich.table import Table
from rich.text import Text

from config import DRM_DEVICE_DIR, DRM_PATHS, drm_is_configured, resolve_ffmpeg, resolve_mp4decrypt

# ── Tema terminal retro / checker ─────────────────────────────────────────────
APP_NAME = "LionDownloader"
APP_TAGLINE = "chat media extractor"
APP_VERSION = "v2.0.1"
APP_CODENAME = "PHANTOM"
WINDOW_TITLE = f"{APP_NAME} v.{APP_VERSION.lstrip('v')}"

# Posizione testo accanto al leone (riga da cui parte il blocco)
BANNER_META_TOP_LINES = 7
BANNER_META_COL_GAP = 1

ACCENT = "bright_cyan"
ACCENT2 = "bright_green"
SUCCESS = "bright_green"
WARN = "yellow1"
ERROR = "bright_red"
MUTED = "grey50"
DIM = "grey35"
GLOW = "cyan"
SMALL = "grey62"
LIGHT = "grey70"
ORANGE = "orange1"

CHAT_REFRESH_SECONDS = 10
CREATOR_REFRESH_COLORS = (MUTED, WARN, SUCCESS)  # grigio -> giallo -> verde ad ogni refresh

PANEL_BOX = box.MINIMAL
TABLE_BOX = box.HEAVY_HEAD
TAG_BOX = box.MINIMAL
DOT = ":"
_BRAILLE_BLANK = "\u2800"  # spazio vuoto nel disegno braille

console = Console(force_terminal=True, highlight=False, legacy_windows=False)

# Incolla qui la dot art: ':' (ASCII) oppure braille/unicode
_LION_BITMAP = """

⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣀⣀⡀⠀⢠⠀⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣀⣠⢀⠂⠻⣿⣧⢸⣾⣾⡼⠉⠤⣄⣄⣀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⣈⣯⡥⠥⠄⣀⢀⠈⠌⠳⣻⠋⠀⡀⠛⠺⠫⣅⡀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠑⣙⢽⣿⣿⠋⣀⡊⣍⡻⣦⣧⣳⣵⢫⢭⣑⢨⠉⣷⣷⢶⢄⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⢀⣾⠿⣛⣀⢅⣯⠝⠊⠈⢚⠏⠁⠑⠫⣵⡁⢆⣛⠿⣷⢇⠄⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠐⣽⠏⢀⣡⣭⣵⠒⠀⠀⠀⢘⠆⠀⠀⠀⠲⣯⣭⣌⡀⠈⢗⡀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⣼⡏⠐⠩⣫⣾⡕⠀⠲⢦⠀⠰⡁⠀⣰⠶⠀⢪⣷⣝⡋⠅⢺⠄⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠨⢹⡃⡠⢫⣿⣿⣃⠀⠀⢈⠂⠀⠀⠠⡂⠀⠀⢰⣿⣟⢿⠐⣼⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⢀⣵⠇⡀⢰⣽⣿⣿⡔⢠⠒⠁⠀⠀⠀⠪⠄⢨⣾⣿⣿⣎⡃⣟⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠋⢠⣪⠃⠎⠘⣿⣿⣿⠄⠉⠙⢻⠾⠛⠉⠄⣿⣿⣿⣷⡝⠹⡼⠖⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠺⢿⠁⢀⠰⢰⢫⣿⣿⣷⡁⢀⣰⣄⡀⢀⠵⢿⣿⣿⣿⣿⢀⣿⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⢀⢿⢰⢰⠀⣇⢸⢹⣿⣿⡏⠀⠀⠀⠈⠨⣇⠸⣿⣿⣿⡟⢰⠫⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⢹⣾⣿⣄⢻⣜⠌⠿⣿⣷⣴⣰⣴⣰⣼⣿⣸⠻⢸⡇⠁⢜⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠺⡏⠸⡟⣷⣿⣾⣧⣂⠙⣿⣿⣿⣿⢏⡏⢎⠂⠘⠄⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠆⠀⠅⢹⠻⣿⣟⣾⣸⢏⡿⡙⠡⠞⠈⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠈⠀⢸⠿⡿⡏⠀⠁⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠘⠂⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀
⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀⠀

"""

_PROMPT_PREFIX = f"[bold {SUCCESS}]root@lion[/][{DIM}]:[/][bold white]~[/][{DIM}]$[/] "
_SELECT_PREFIX = f"[bold {ACCENT}]>>[/] "


def clear_screen() -> None:
    """Pulisce il terminale all'avvio."""
    try:
        console.clear()
    except Exception:
        if sys.platform == "win32":
            print("\033c", end="", flush=True)
        else:
            print("\033[2J\033[H", end="", flush=True)


def set_console_title(title: str | None = None) -> None:
    """Imposta titolo finestra terminale (es. al posto di Windows PowerShell)."""
    label = title or WINDOW_TITLE
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleTitleW(label)
        except Exception:
            pass
        try:
            sys.stdout.reconfigure(encoding="utf-8")
            sys.stderr.reconfigure(encoding="utf-8")
        except Exception:
            pass
    else:
        try:
            sys.stdout.write(f"\033]0;{label}\007")
            sys.stdout.flush()
        except Exception:
            pass


def setup_console_appearance() -> None:
    """Pulisce schermo, titolo finestra e UTF-8 all'avvio."""
    clear_screen()
    set_console_title()


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _stamp() -> str:
    """Timestamp log senza parentesi (evita MarkupError con HH:MM:SS)."""
    return f"[{DIM}]{_ts()}[/]"


def _tag(label: str, style: str) -> str:
    return f"[{style}][{label}][/]"


def _bar(value: int, total: int, width: int = 16) -> str:
    if total <= 0:
        return f"[{DIM}]{'.' * width}[/]"
    filled = min(width, int(width * value / total))
    return f"[{ACCENT2}]{'#' * filled}[/][{DIM}]{'.' * (width - filled)}[/]"


def _is_blank_art_char(ch: str) -> bool:
    return ch in (" ", "\t", _BRAILLE_BLANK)


def _normalized_lion_rows() -> list[str]:
    """Ritaglio uniforme: stesso margine sinistro/destro su tutte le righe."""
    raw = [
        line
        for line in _LION_BITMAP.strip("\n").splitlines()
        if any(not _is_blank_art_char(ch) for ch in line)
    ]
    if not raw:
        return []

    lefts: list[int] = []
    rights: list[int] = []
    for row in raw:
        start = 0
        while start < len(row) and _is_blank_art_char(row[start]):
            start += 1
        end = len(row)
        while end > start and _is_blank_art_char(row[end - 1]):
            end -= 1
        lefts.append(start)
        rights.append(end)

    crop_l = min(lefts)
    crop_r = max(rights)
    return [row[crop_l:crop_r] for row in raw]


def _lion_width() -> int:
    rows = _normalized_lion_rows()
    return max((len(row) for row in rows), default=0)


def _lion_line_text(row: str) -> Text:
    line = Text()
    for ch in row:
        if _is_blank_art_char(ch):
            line.append(" ")
        elif ch == DOT:
            line.append(DOT, style="bright_cyan")
        else:
            line.append(ch, style="bright_cyan")
    return line


def _banner_meta_lines() -> list[str]:
    ver = APP_VERSION.lstrip("v")
    sep = f"[{DIM}]{'-' * len(APP_TAGLINE)}[/]"
    return [
        f"[{LIGHT}]{APP_NAME}[/] [{ORANGE}]{ver}[/]",
        f"[{DIM}]{APP_TAGLINE}[/]",
        sep,
        f"[{ERROR}]widevine drm content bypass[/]",
    ]


def _compose_banner_side_by_side() -> Text:
    """Leone + testo su righe allineate (colonne fisse, niente sovrapposizioni)."""
    lion_rows = _normalized_lion_rows()
    meta_lines = _banner_meta_lines()
    lion_w = _lion_width()
    gap = " " * BANNER_META_COL_GAP
    output = Text()
    first = True

    for idx, row in enumerate(lion_rows):
        if not first:
            output.append("\n")
        first = False

        lion_part = _lion_line_text(row)
        output.append_text(lion_part)
        if len(row) < lion_w:
            output.append(" " * (lion_w - len(row)))
        output.append(gap)

        meta_idx = idx - BANNER_META_TOP_LINES
        if 0 <= meta_idx < len(meta_lines):
            output.append_text(Text.from_markup(meta_lines[meta_idx]))

    return output


def _banner_meta_stacked() -> Text:
    return Text.from_markup("\n".join(_banner_meta_lines()))


def print_presentation_divider() -> None:
    """Linea tra splash (banner) e area operativa del programma."""
    width = max(console.size.width, 40)
    console.print()
    console.print(f"[{DIM}]{'-' * width}[/]")
    console.print()


def print_banner() -> None:
    set_console_title()
    term_w = max(console.size.width, 40)
    lion_w = _lion_width()
    meta_w = max(len(APP_NAME) + len(APP_VERSION) + 1, len(APP_TAGLINE), 28)
    stacked = term_w < lion_w + meta_w + BANNER_META_COL_GAP + 4

    if stacked:
        for row in _normalized_lion_rows():
            console.print(_lion_line_text(row))
        console.print()
        console.print(_banner_meta_stacked())
    else:
        console.print(_compose_banner_side_by_side())

    print_presentation_divider()


def print_rule(label: str = "") -> None:
    if label:
        console.print(
            Text.assemble(
                (":: ", ACCENT),
                (label, f"bold {ACCENT}"),
                (" ::", ACCENT),
            )
        )
    else:
        console.print()


def print_success(message: str) -> None:
    console.print(
        Panel(
            message,
            title=f" {_tag('HIT', SUCCESS)} ",
            border_style=SUCCESS,
            box=TAG_BOX,
            padding=(0, 1),
        )
    )


def print_error(message: str, title: str = "Errore") -> None:
    console.print(
        Panel(
            message,
            title=f" {_tag('DEAD', ERROR)} {title} ",
            border_style=ERROR,
            box=TAG_BOX,
            padding=(0, 1),
        )
    )


def print_warning(message: str, title: str = "Attenzione") -> None:
    console.print(
        Panel(
            message,
            title=f" {_tag('WARN', WARN)} {title} ",
            border_style=WARN,
            box=TAG_BOX,
            padding=(0, 1),
        )
    )


def print_info(message: str) -> None:
    console.print(
        f"{_stamp()} {_tag('SYS', ACCENT)} [{MUTED}]{message}[/]"
    )


def loading_status(message: str) -> Status:
    text = (
        f"{_stamp()} {_tag('SCAN', GLOW)} "
        f"[{ACCENT2}]{message}[/]"
    )
    return Status(text, console=console, spinner="toggle6", speed=0.65)


def _status_icon(ok: bool) -> str:
    if ok:
        return f"{_tag('OK', SUCCESS)}"
    return f"{_tag('NO', ERROR)}"


def print_section_divider() -> None:
    """Separatore tra sezioni (es. lista chat / command interface)."""
    width = max(console.size.width, 40)
    console.print(f"[{ACCENT}]{'-' * width}[/]")


def _creator_color(refresh_tick: int) -> str:
    return CREATOR_REFRESH_COLORS[refresh_tick % len(CREATOR_REFRESH_COLORS)]


def print_session_panel(username: str, *, refresh_tick: int = 0) -> None:
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="white", justify="right")
    grid.add_column(style="bold white")
    grid.add_row("STATUS", _tag("LIVE", SUCCESS))
    grid.add_row("ACCOUNT", f"@{username}")
    grid.add_row("SYNC", now)
    if refresh_tick:
        pulse = ("SYNC", "PULSE", "LIVE")[refresh_tick % 3]
        grid.add_row("REFRESH", _tag(pulse, _creator_color(refresh_tick)))
    console.print(
        Panel(
            grid,
            title=f" {_tag('SESSION', ACCENT)} ",
            border_style=ACCENT,
            box=PANEL_BOX,
            padding=(0, 1),
        )
    )


def print_auth_required(message: str) -> None:
    console.print(
        Panel(
            Group(
                Text.from_markup(f"{_tag('LOCKED', ERROR)} {message}"),
                Text(""),
                Text.assemble(
                    ("RUN option ", MUTED),
                    ("01", f"bold {ACCENT2}"),
                    ("  // login account", DIM),
                ),
            ),
            title=f" {_tag('AUTH', WARN)} REQUIRED ",
            border_style=ERROR,
            box=PANEL_BOX,
            padding=(0, 1),
        )
    )


def print_drm_badge(session_drm_enabled: bool) -> None:
    if session_drm_enabled:
        label = f"{_tag('ARMED', SUCCESS)}  WIDEVINE L3 ACTIVE"
        style = SUCCESS
    elif drm_is_configured():
        label = f"{_tag('FAULT', WARN)}  CDM LOAD FAILED"
        style = WARN
    else:
        label = f"{_tag('OFF', MUTED)}  DRM DISABLED  ({DRM_DEVICE_DIR.name}/)"
        style = MUTED

    console.print(
        Panel(
            Text.from_markup(label),
            border_style=style,
            box=box.SIMPLE_HEAVY,
            padding=(0, 1),
        )
    )


def print_drm_config_panel() -> None:
    mp4 = resolve_mp4decrypt()
    ff = resolve_ffmpeg()
    rows = Table(
        box=TABLE_BOX,
        border_style=DIM,
        header_style=f"bold {GLOW}",
        show_edge=False,
        pad_edge=False,
    )
    rows.add_column("MODULE", style=MUTED)
    rows.add_column("STATE", justify="center")
    rows.add_column("PATH", style=DIM, overflow="fold")
    rows.add_row("device_client_id_blob", _status_icon(DRM_PATHS["device_client_blob"].is_file()), str(DRM_PATHS["device_client_blob"]))
    rows.add_row("device_private_key", _status_icon(DRM_PATHS["device_private_key"].is_file()), str(DRM_PATHS["device_private_key"]))
    rows.add_row(
        "mp4decrypt",
        _status_icon(bool(mp4)),
        f"[{SUCCESS}]{mp4}[/]" if mp4 else f"[{ERROR}]NOT FOUND[/]",
    )
    rows.add_row(
        "ffmpeg",
        _status_icon(bool(ff)),
        f"[{SUCCESS}]{ff}[/]" if ff else f"[{ERROR}]NOT FOUND[/]",
    )
    console.print(
        Panel(
            Group(
                Text.from_markup(f"[{MUTED}]ROOT[/]  {DRM_DEVICE_DIR}"),
                rows,
            ),
            title=f" {_tag('DRM', ACCENT)} MODULE CHECK ",
            border_style=ACCENT,
            box=PANEL_BOX,
            padding=(0, 1),
        )
    )
    if not drm_is_configured():
        console.print(f"{_stamp()} {_tag('HINT', WARN)} drop CDM blobs + mp4decrypt.exe into drm_device/")


def print_chats_table(
    chats: list[dict[str, Any]],
    *,
    format_time: Any,
    safe_text: Any,
    video_counts: dict[str, tuple[int, int]] | None = None,
    refresh_tick: int = 0,
) -> None:
    """video_counts: chat_id -> (video_total, drm_count)."""
    show_video = bool(video_counts)
    creator_color = _creator_color(refresh_tick)
    table = Table(
        title=f"[bold {ACCENT}]TARGET LIST[/]  [white]{len(chats)} entries[/]",
        title_style="",
        box=TABLE_BOX,
        border_style=ACCENT,
        header_style=f"bold {ACCENT}",
        show_lines=False,
        pad_edge=True,
    )
    table.add_column("IDX", style=f"bold {ACCENT}", justify="right", width=4)
    table.add_column("CREATOR", min_width=18)
    if show_video:
        table.add_column("VID", justify="right", style="white", width=5)
        table.add_column("DRM", justify="right", style=WARN, width=5)
    table.add_column("PING", style="white", width=10)
    table.add_column("LAST MSG", style="white", overflow="fold", max_width=34)

    for idx, chat in enumerate(chats, start=1):
        username = f"@{chat['username']}"
        when = format_time(chat.get("last_message_at"))
        preview = safe_text(chat.get("last_message") or "", max_len=34) or "-"
        creator_cell = f"[bold {creator_color}]{username}[/]"
        row: list[str] = [f"{idx:03d}", creator_cell]
        if show_video:
            vid, drm = video_counts.get(str(chat["id"]), (0, 0))
            drm_cell = f"[{SUCCESS}]{drm}[/]" if drm else "[white]0[/]"
            row.extend([str(vid), drm_cell])
        row.extend([when, preview])
        table.add_row(*row)

    console.print(table)


def print_chat_picker_screen(
    username: str,
    chats: list[dict[str, Any]],
    refresh_tick: int,
    *,
    format_time: Any,
    safe_text: Any,
    video_counts: dict[str, tuple[int, int]] | None = None,
    clear_before: bool = False,
) -> None:
    """Schermata completa selezione chat (session + lista + divider + comandi)."""
    if clear_before:
        clear_screen()
    console.print()
    print_session_panel(username, refresh_tick=refresh_tick)
    console.print()
    print_chats_table(
        chats,
        format_time=format_time,
        safe_text=safe_text,
        video_counts=video_counts,
        refresh_tick=refresh_tick,
    )
    print_section_divider()
    print_interactive_help(len(chats))


def print_download_header(username: str, output_dir: str) -> None:
    grid = Table.grid(padding=(0, 2))
    grid.add_column(style=MUTED, justify="right")
    grid.add_column(style=f"bold {ACCENT2}")
    grid.add_row("TARGET", f"@{username}")
    grid.add_row("DUMP", output_dir)
    grid.add_row("PIPE", _tag("RUNNING", GLOW))
    console.print(
        Panel(
            grid,
            title=f" {_tag('HARVEST', ACCENT)} ",
            border_style=ACCENT,
            box=PANEL_BOX,
            padding=(0, 1),
        )
    )


def print_media_scan(
    total: int,
    by_type: dict[str, int],
    drm_count: int,
    *,
    drm_enabled: bool,
    no_drm: bool,
) -> None:
    lines: list[str | Text] = []
    lines.append(
        Text.from_markup(
            f"{_tag('FOUND', GLOW)}  [bold]{total}[/] media objects in buffer"
        )
    )
    if by_type:
        parts = [
            f"[{ACCENT2}]{count:>3}[/][{MUTED}] {kind.upper()}[/]"
            for kind, count in sorted(by_type.items())
        ]
        lines.append(Text.from_markup("  " + "  |  ".join(parts)))

    if drm_count:
        if drm_enabled and not no_drm:
            lines.append(
                Text.from_markup(
                    f"  {_tag('DRM', WARN)} {drm_count} widevine streams  "
                    f"{_tag('QUEUED', SUCCESS)}"
                )
            )
        else:
            lines.append(
                Text.from_markup(
                    f"  {_tag('DRM', WARN)} {drm_count} widevine streams  "
                    f"{_tag('SKIP', MUTED)}"
                )
            )

    console.print(
        Panel(
            Group(*lines),
            title=f" {_tag('RECON', ACCENT)} ",
            border_style=DIM,
            box=TAG_BOX,
            padding=(0, 1),
        )
    )


def print_download_stats(stats: dict[str, Any]) -> None:
    downloaded = stats.get("downloaded", 0)
    skipped = stats.get("skipped", 0)
    failed = stats.get("failed", 0)
    drm_ok = stats.get("drm_downloaded", 0)
    drm_skip = stats.get("drm_skipped", 0)
    drm_fail = stats.get("drm_failed", 0)
    total = max(downloaded + skipped + failed, 1)

    grid = Table.grid(padding=(0, 2))
    grid.add_column(justify="right", style=MUTED, width=12)
    grid.add_column(justify="left", width=18)
    grid.add_column(justify="left")

    def row(label: str, value: int, color: str, tag: str) -> None:
        if value:
            grid.add_row(
                label,
                Text.from_markup(f"{_tag(tag, color)} {value}"),
                _bar(value, total),
            )

    row("HITS", downloaded, SUCCESS, "SAVE")
    row("SKIPPED", skipped, MUTED, "SKIP")
    row("FAILS", failed, ERROR, "ERR")
    if stats.get("drm_protected"):
        row("DRM OK", drm_ok, SUCCESS, "KEY")
        row("DRM SKIP", drm_skip, WARN, "BYPASS")
        row("DRM FAIL", drm_fail, ERROR, "LOST")

    console.print(
        Panel(
            grid,
            title=f" {_tag('REPORT', SUCCESS)} ",
            border_style=SUCCESS,
            box=PANEL_BOX,
            padding=(0, 1),
        )
    )


def prompt_chat_index(chat_count: int, *, video_mode: bool = False) -> int | None:
    """Chiede all'utente quale chat scaricare. None = annulla."""
    console.print()
    if video_mode:
        console.print(
            f"{_stamp()} {_tag('HINT', WARN)} "
            f"pick target with [bold {WARN}]DRM > 0[/] for widevine test"
        )
    hint = f"{_SELECT_PREFIX}IDX [1-{chat_count}]  [{MUTED}]abort: q[/]: "
    while True:
        raw = console.input(hint).strip()
        if raw.lower() in ("q", "quit", "exit", ""):
            return None
        try:
            index = int(raw)
        except ValueError:
            print_warning("invalid input - enter index or q")
            continue
        if 1 <= index <= chat_count:
            console.print(
                f"{_stamp()} {_tag('LOCK', GLOW)} "
                f"target [{ACCENT2}]#{index:03d}[/] selected"
            )
            return index
        print_warning(f"range 1-{chat_count}")


def print_interactive_help(chat_count: int) -> None:
    console.print()
    print_rule("COMMAND INTERFACE")
    rows = Table.grid(padding=(0, 2))
    rows.add_column(style=f"bold {ACCENT}", width=14)
    rows.add_column(style="white")
    rows.add_row(
        f"[{SUCCESS}]1-{chat_count}[/]",
        "select creator -> download [bold]IMG + VID[/] (skip cached)",
    )
    rows.add_row("[white]q[/]", "back to main menu")
    console.print(rows)
    console.print()


def _read_line_timed(prompt: str, timeout: float) -> tuple[str | None, bool]:
    """Legge input con timeout. (None, True) = scaduto; (linea, False) = input utente."""
    import time

    if sys.platform == "win32":
        import msvcrt

        console.print(prompt, end="")
        buffer: list[str] = []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in ("\r", "\n"):
                    console.print()
                    return "".join(buffer).strip(), False
                if ch == "\x08":
                    if buffer:
                        buffer.pop()
                        console.print("\b \b", end="")
                elif ch == "\x03":
                    raise KeyboardInterrupt
                else:
                    buffer.append(ch)
                    console.print(ch, end="")
            time.sleep(0.05)
        console.print()
        return None, True

    import select

    console.print(prompt, end="")
    if select.select([sys.stdin], [], [], timeout)[0]:
        line = sys.stdin.readline().strip()
        return line, False
    console.print()
    return None, True


def prompt_interactive_chat_timed(
    chat_count: int,
    timeout: float = CHAT_REFRESH_SECONDS,
) -> tuple[int | None, bool]:
    """
    Attende scelta chat; auto-refresh se timeout.
    Ritorna (indice|None, timed_out).
    """
    hint = (
        f"{_SELECT_PREFIX}TARGET [1-{chat_count}]  "
        f"[white]q=menu[/]  [{ACCENT}]auto-refresh {int(timeout)}s[/]: "
    )
    while True:
        raw, timed_out = _read_line_timed(hint, timeout)
        if timed_out:
            return None, True
        if raw is None:
            return None, False
        raw = raw.strip()
        if raw.lower() in ("q", "quit", "exit"):
            return None, False
        try:
            index = int(raw)
        except ValueError:
            print_warning("invalid - number or q")
            hint = (
                f"{_SELECT_PREFIX}TARGET [1-{chat_count}]  "
                f"[white]q=menu[/]: "
            )
            continue
        if 1 <= index <= chat_count:
            console.print(
                f"{_stamp()} {_tag('LOCK', SUCCESS)} "
                f"[bold white]#{index:03d}[/] armed for extraction"
            )
            return index, False
        print_warning(f"range 1-{chat_count}")


def prompt_interactive_chat(chat_count: int) -> int | None:
    """Chiede quale chat scaricare (bloccante, senza auto-refresh). None = esci."""
    hint = (
        f"{_SELECT_PREFIX}TARGET [1-{chat_count}]  "
        f"[white]q=menu[/]: "
    )
    while True:
        raw = console.input(hint).strip()
        if raw.lower() in ("q", "quit", "exit"):
            return None
        try:
            index = int(raw)
        except ValueError:
            print_warning("invalid - number or q")
            continue
        if 1 <= index <= chat_count:
            console.print(
                f"{_stamp()} {_tag('LOCK', SUCCESS)} "
                f"[bold white]#{index:03d}[/] armed for extraction"
            )
            return index
        print_warning(f"range 1-{chat_count}")


def prompt_continue_download() -> bool:
    """True = torna al menu chat, False = esci."""
    console.print()
    raw = console.input(
        f"{_PROMPT_PREFIX}another target? [{MUTED}]y/n[/] [dim]default y[/]: "
    ).strip().lower()
    return raw in ("", "s", "si", "y", "yes")


def _menu_option_key(number: str, style: str, *, bold: bool = False) -> Text:
    """Chiave menu con parentesi quadre visibili (es. [03])."""
    key_style = f"bold {style}" if bold else style
    return Text.assemble(
        ("[", key_style),
        (number, key_style),
        ("]", key_style),
    )


def print_main_menu(*, auth_ready: bool, auth_hint: str = "") -> None:
    """Menu principale all'avvio di main.py."""
    console.print()
    print_rule("MAIN MENU")
    status = _tag("READY", SUCCESS) if auth_ready else _tag("OFFLINE", ERROR)
    console.print(f"  [{MUTED}]session[/]  {status}")
    if auth_hint and not auth_ready:
        console.print(f"  [{MUTED}]note[/]    [{DIM}]{auth_hint}[/]")
    console.print()

    rows = Table.grid(padding=(0, 2))
    rows.add_column(style=f"bold {ACCENT}", width=8)
    rows.add_column(style="white")
    rows.add_row(_menu_option_key("01", ACCENT), "login account (cookie / x-bc)")
    rows.add_row(_menu_option_key("02", ACCENT), "check widevine DRM status")
    if auth_ready:
        rows.add_row(
            _menu_option_key("03", ACCENT),
            "open chats -> select creator -> download [bold]IMG + VID[/]",
        )
    else:
        rows.add_row(
            _menu_option_key("03", DIM),
            f"[{MUTED}]chat download[/]  {_tag('LOCKED', WARN)} login required",
        )
    rows.add_row(_menu_option_key("00", ERROR, bold=True), "exit")
    console.print(rows)
    console.print()


def prompt_main_menu_choice(*, auth_ready: bool) -> str | None:
    """Ritorna '1', '2', '3', '0' oppure None se esci."""
    while True:
        raw = console.input(
            f"{_SELECT_PREFIX}option [01/02/03/00]: "
        ).strip().lower()
        if raw in ("0", "00", "q", "quit", "exit"):
            return "0"
        if raw in ("1", "01"):
            return "1"
        if raw in ("2", "02"):
            return "2"
        if raw in ("3", "03"):
            if not auth_ready:
                print_warning("option 03 locked - complete login first (01)")
                continue
            return "3"
        print_warning("choose 01, 02, 03 or 00")


def prompt_return_main_menu() -> None:
    console.print()
    console.input(f"[{MUTED}]press Enter to return to main menu...[/]")


def print_empty_chats() -> None:
    print_warning("no targets in scope - empty chat list", title="NULL")


def print_interrupted() -> None:
    print_warning("signal caught - operation halted", title="ABORT")


def format_relative_time(iso_date: str | None) -> str:
    if not iso_date:
        return "-"
    try:
        dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
        delta = (
            datetime.now(dt.tzinfo) - dt
            if dt.tzinfo
            else datetime.utcnow() - dt.replace(tzinfo=None)
        )
        hours = int(delta.total_seconds() // 3600)
        if hours < 1:
            return "NOW"
        if hours < 24:
            return f"{hours}H"
        days = hours // 24
        if days == 1:
            return "1D"
        return f"{days}D"
    except (ValueError, TypeError):
        return iso_date[:10] if iso_date else "-"
