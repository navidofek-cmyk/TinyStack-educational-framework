# CLI — příkazová řádka pro TinyStack.
#
# Co je entry point?
# ===================
# Entry point v pyproject.toml řekne Pythonu:
# "Když uživatel napíše 'tinystack' v terminálu, zavolej tuto funkci."
#
# Nainstaluj balíček (uv sync) a pak můžeš psát:
#   tinystack runserver
#   tinystack version
#
# argparse = standardní Python modul pro parsování CLI argumentů.
# Je to jako číšník který rozumí objednávkám zákazníků.

import argparse
import sys


def main():
    """Hlavní CLI vstupní bod."""
    parser = argparse.ArgumentParser(
        prog="tinystack",
        description="TinyStack — vzdělávací mini web framework",
    )
    # Přidáme podpříkazy (subcommands)
    # Podobně jako: git commit, git push, git status
    subparsers = parser.add_subparsers(dest="command", help="Příkaz")

    # Podpříkaz: runserver
    run_parser = subparsers.add_parser("runserver", help="Spustí vývojový server")
    run_parser.add_argument("--host", default="0.0.0.0", help="Host (výchozí: 0.0.0.0)")
    run_parser.add_argument("--port", type=int, default=8888, help="Port (výchozí: 8888)")

    # Podpříkaz: version
    subparsers.add_parser("version", help="Zobrazí verzi frameworku")

    # Podpříkaz: info
    subparsers.add_parser("info", help="Zobrazí informace o prostředí")

    # Parsujeme argumenty ze sys.argv (příkazové řádky)
    args = parser.parse_args()

    # Dispatchujeme na správnou funkci
    if args.command == "runserver":
        cmd_runserver(args)
    elif args.command == "version":
        cmd_version()
    elif args.command == "info":
        cmd_info()
    else:
        # Žádný příkaz -> zobraz nápovědu
        parser.print_help()
        sys.exit(1)


def cmd_runserver(args):
    """Spustí vývojový server."""
    print(f"Spouštím TinyStack server na {args.host}:{args.port}")
    print("Pro použití importuj TinyStack app a zavolej app.run()")


def cmd_version():
    """Zobrazí verzi frameworku."""
    from . import __version__

    print(f"TinyStack v{__version__}")


def cmd_info():
    """Zobrazí informace o prostředí."""
    import sys
    from . import __version__

    print(f"TinyStack:  v{__version__}")
    print(f"Python:     {sys.version}")
    print(f"Platform:   {sys.platform}")


if __name__ == "__main__":  # pragma: no cover
    main()
