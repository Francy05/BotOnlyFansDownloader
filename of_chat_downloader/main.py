"""Entry point LionDownloader."""

from cli import cli
import cli_ui


def main() -> None:
    cli_ui.setup_console_appearance()
    cli()


if __name__ == "__main__":
    main()
