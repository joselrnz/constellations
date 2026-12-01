"""constellations: see your notes as a graph, and keep an AI-maintained wiki.

constellations graph NOTES_DIR            draw any folder of Markdown notes
constellations init my-wiki               start a wiki (raw/, wiki/, graph/)
constellations ingest paper.pdf           add a source to the wiki (AI)
constellations query "what about X?"      answer from the wiki (AI)
constellations lint                       check the wiki (AI for content)
constellations health                     check the wiki's structure (no AI)
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable

from constellations.cli.commands import COMMANDS, Command


class App:
    """Builds the argument parser from the command classes and runs the chosen one."""

    def __init__(self, commands: Iterable[type[Command]] = COMMANDS) -> None:
        self.commands = {cls.name: cls() for cls in commands}

    def parser(self) -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(
            prog="constellations",
            description=__doc__.split("\n\n")[0],
            epilog="\n".join(__doc__.split("\n\n")[1:]),
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        sub = parser.add_subparsers(dest="command", required=True)
        for name, command in self.commands.items():
            command.add_arguments(sub.add_parser(name, help=command.help, description=command.help))
        return parser

    def run(self, argv: list[str] | None = None) -> int:
        for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252 and crash on "→"
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        args = self.parser().parse_args(argv)
        try:
            return self.commands[args.command].run(args)
        except FileNotFoundError as exc:
            print(f"constellations: {exc}", file=sys.stderr)
            return 2
        except Exception as exc:  # AI and API errors end the command with a plain message
            if type(exc).__module__.startswith(("constellations.ai", "anthropic")):
                print(f"constellations: {exc}", file=sys.stderr)
                return 3
            raise


def main(argv: list[str] | None = None) -> int:
    return App().run(argv)
