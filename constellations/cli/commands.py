"""One class per command. Each adds its own arguments and runs with the parsed namespace."""

from __future__ import annotations

import argparse
import sys
import time
import webbrowser
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from constellations.graph import BuildOptions, GraphBuilder
from constellations.layout import Point
from constellations.render import Exporter, HtmlExporter, JsonExporter, SvgExporter
from constellations.view import GraphReport, ViewBuilder, ViewData
from constellations.wiki import META_FILES, Wiki

if TYPE_CHECKING:
    from constellations.ai import AIClient
    from constellations.graph import Graph
    from constellations.live import ChangeTracker

EFFORTS = ("low", "medium", "high", "xhigh", "max")


class GraphTarget(BaseModel):
    """Where a graph is read from and written to."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    notes_dir: Path
    html_path: Path
    title: str
    wiki: Wiki | None = None


class Command(ABC):
    name: str = ""
    help: str = ""

    @abstractmethod
    def add_arguments(self, parser: argparse.ArgumentParser) -> None: ...

    @abstractmethod
    def run(self, args: argparse.Namespace) -> int: ...

    # ---------------------------------------------------------------- shared options

    @staticmethod
    def add_wiki_argument(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--wiki", type=Path, default=Path("."), help="wiki folder (default: current folder)")

    @staticmethod
    def add_ai_arguments(parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--model", help="Claude model (default: claude-opus-5-5, or $CONSTELLATIONS_MODEL)")
        parser.add_argument("--effort", default="high", choices=EFFORTS, help="how hard the AI thinks (default: high)")

    @staticmethod
    def client(args: argparse.Namespace) -> AIClient:
        from constellations.ai import AIClient

        return AIClient(model=args.model, effort=args.effort)


class GraphCommand(Command):
    name = "graph"
    help = "draw a folder of notes (or a wiki) as HTML, SVG and JSON"

    def add_arguments(self, p: argparse.ArgumentParser) -> None:
        p.add_argument("folder", type=Path, nargs="?", help="notes folder, or a wiki (default: current folder)")
        p.add_argument(
            "-o", "--output", type=Path, help="HTML file (default: <folder>-graph.html; graph/graph.html in a wiki)"
        )
        p.add_argument("--svg", nargs="?", const="", metavar="FILE", help="also write a static SVG")
        p.add_argument("--json", nargs="?", const="", metavar="FILE", help="also write the graph as JSON")
        p.add_argument("--report", nargs="?", const="", metavar="FILE", help="also write a Markdown report")
        p.add_argument("--no-html", action="store_true", help="skip the HTML file")
        p.add_argument("--title", help="title on the page (default: folder name)")
        p.add_argument(
            "--infer", action="store_true", help="ask the AI for links the notes do not have yet (costs tokens)"
        )
        p.add_argument("--min-confidence", type=float, default=0.5, help="drop AI-found links below this (default 0.5)")
        p.add_argument("--tags", action="store_true", help="add a node for each #tag")
        p.add_argument("--headings", action="store_true", help="add a node for each heading inside a note")
        p.add_argument("--all-files", action="store_true", help="add every file in the folder, not only linked ones")
        p.add_argument("--no-unresolved", action="store_true", help="leave out links to notes that do not exist")
        p.add_argument("--no-mentions", action="store_true", help="do not look for notes named without a link")
        p.add_argument("--no-text", action="store_true", help="leave note text out of the page (smaller file)")
        p.add_argument("--hidden", action="store_true", help="include hidden files and folders")
        self.add_ai_arguments(p)

    def defaults(self, folder: Path) -> argparse.Namespace:
        """The arguments `graph FOLDER` would get, for commands that redraw the graph afterwards."""
        parser = argparse.ArgumentParser()
        self.add_arguments(parser)
        return parser.parse_args([str(folder)])

    def run(self, args: argparse.Namespace) -> int:
        target = self.locate(args)
        if target is None:
            return 2
        view = self.make_view(args, target)
        if view is None:
            return 1
        print(view.stats.summary())
        self.export(args, target, view)
        if target.wiki:
            target.wiki.log("graph", "Graph redrawn", view.stats.summary())
        return 0

    # ---------------------------------------------------------------- steps (shared with watch)

    def locate(self, args: argparse.Namespace) -> GraphTarget | None:
        """Work out what to read and where to write: a wiki uses wiki/ and graph/graph.html."""
        folder = (args.folder or Path(".")).expanduser()
        wiki = Wiki(folder)
        in_wiki = wiki.exists() and folder.resolve() != wiki.pages_dir
        notes_dir = wiki.pages_dir if in_wiki else folder
        if not notes_dir.is_dir():
            print(f"constellations: not a folder: {notes_dir}", file=sys.stderr)
            return None
        name = (wiki.root if in_wiki else folder.resolve()).name
        default = wiki.graph_dir / "graph.html" if in_wiki else Path(f"{name}-graph.html")
        return GraphTarget(
            notes_dir=notes_dir.resolve(),
            html_path=(args.output or default).expanduser().resolve(),
            title=args.title or name,
            wiki=wiki if in_wiki else None,
        )

    def make_view(
        self, args: argparse.Namespace, target: GraphTarget, previous: dict[str, Point] | None = None
    ) -> ViewData | None:
        options = BuildOptions(
            tags=args.tags,
            headings=args.headings,
            all_files=args.all_files,
            unresolved=not args.no_unresolved,
            hidden=args.hidden,
            text=not args.no_text,
            mentions=not args.no_mentions,
            exclude=tuple(META_FILES) if target.wiki else (),
        )
        graph = GraphBuilder(target.notes_dir, options).build()
        if not graph.nodes:
            print(f"constellations: no Markdown notes in {target.notes_dir}", file=sys.stderr)
            return None
        if args.infer:
            self._find_links(args, graph, target.html_path.parent)
        return ViewBuilder(graph, title=target.title, out_dir=target.html_path.parent).build(previous)

    def export(self, args: argparse.Namespace, target: GraphTarget, view: ViewData, quiet: bool = False) -> None:
        html_path = target.html_path
        jobs: list[tuple[Exporter, Path]] = [] if args.no_html else [(HtmlExporter(), html_path)]
        if args.svg is not None:
            jobs.append((SvgExporter(), self._target(args.svg, html_path, ".svg")))
        if args.json is not None:
            jobs.append((JsonExporter(), self._target(args.json, html_path, ".json")))
        written = [exporter.write(view, path) for exporter, path in jobs]
        if args.report is not None:
            path = self._target(args.report, html_path.with_name(html_path.stem + "-report.html"), ".md")
            path.write_text(GraphReport.from_view(view).to_markdown(), encoding="utf-8", newline="\n")
            written.append(path)
        if not quiet:
            for path in written:
                print(f"wrote {path}")

    def _find_links(self, args: argparse.Namespace, graph: Graph, out_dir: Path) -> None:
        from constellations.ai import LinkFinder

        client = self.client(args)
        finder = LinkFinder(client, out_dir / ".constellations" / "ai-links.json", args.min_confidence)
        print(
            f"asking the AI about {len(finder.pending(graph))} new or changed notes "
            f"({len(graph.notes())} in all; unchanged notes come from the cache)"
        )
        added = finder.run(graph, lambda i, n, note: print(f"  {i}/{n} {note.label}"))
        print(f"{added} AI-found links; {client.usage.summary()}")

    @staticmethod
    def _target(value: str, html_path: Path, suffix: str) -> Path:
        return Path(value).expanduser().resolve() if value else html_path.with_suffix(suffix)


class WatchCommand(GraphCommand):
    name = "watch"
    help = "redraw the graph whenever a note changes; the open page reloads itself"

    def add_arguments(self, p: argparse.ArgumentParser) -> None:
        super().add_arguments(p)
        p.add_argument("--port", type=int, default=8765, help="local web server port (default 8765; 0 picks one)")
        p.add_argument("--interval", type=float, default=1.0, help="seconds between checks for changes (default 1)")
        p.add_argument("--open", action="store_true", help="open the page in the browser")

    def run(self, args: argparse.Namespace) -> int:
        from constellations.live import ChangeTracker, FolderWatcher, LiveServer

        target = self.locate(args)
        if target is None:
            return 2
        args.no_html = False
        tracker = ChangeTracker()
        target.html_path.parent.mkdir(parents=True, exist_ok=True)
        self._build(args, target, tracker, first=True)
        server = LiveServer(target.html_path.parent, args.port).start()
        url = server.url(target.html_path)
        print(f"watching {target.notes_dir}")
        print(f"open {url}  (Ctrl+C to stop)")
        if args.open:
            webbrowser.open(url)
        watcher = FolderWatcher(target.notes_dir, args.interval, args.hidden)
        try:
            while True:
                changed = watcher.wait()
                print(f"changed: {', '.join(changed[:5])}" + (" and more" if len(changed) > 5 else ""))
                self._build(args, target, tracker)
        except KeyboardInterrupt:
            print("stopped")
        finally:
            server.stop()
        return 0

    def _build(
        self, args: argparse.Namespace, target: GraphTarget, tracker: ChangeTracker, first: bool = False
    ) -> None:
        started = time.perf_counter()
        view = self.make_view(args, target, tracker.positions)
        if view is None:
            return
        view.live = True
        view.changes = tracker.compare(view)
        self.export(args, target, view, quiet=not first)
        target.html_path.with_suffix(".version").write_text(str(time.time_ns()), encoding="utf-8")
        took = time.perf_counter() - started
        if first:
            print(view.stats.summary())
        elif view.changes:
            c = view.changes
            print(
                f"rebuilt in {took:.1f}s: {len(c.new_nodes)} new notes, {len(c.new_edges)} new links, "
                f"{len(c.removed)} removed"
            )


class InitCommand(Command):
    name = "init"
    help = "start a wiki: raw/, wiki/ (index, log, overview), graph/"

    def add_arguments(self, p: argparse.ArgumentParser) -> None:
        p.add_argument("folder", type=Path, nargs="?", default=Path("."))

    def run(self, args: argparse.Namespace) -> int:
        wiki = Wiki(args.folder)
        created = wiki.init()
        print(f"wiki at {wiki.root}" + ("" if created else " (already set up)"))
        for path in created:
            print(f"  created {path.relative_to(wiki.root)}")
        print("next: put sources in raw/ and run  constellations ingest raw/<file>")
        return 0


class IngestCommand(Command):
    name = "ingest"
    help = "add source files to the wiki (AI)"

    def add_arguments(self, p: argparse.ArgumentParser) -> None:
        p.add_argument("files", type=Path, nargs="+")
        p.add_argument("--no-graph", action="store_true", help="do not redraw the graph afterwards")
        self.add_wiki_argument(p)
        self.add_ai_arguments(p)

    def run(self, args: argparse.Namespace) -> int:
        from constellations.ai import Ingester

        client = self.client(args)
        ingester = Ingester(Wiki(args.wiki), client)
        for file in args.files:
            print(f"ingesting {file} ...")
            result = ingester.ingest(file)
            print(f"  {result.source}: {len(result.created)} pages created, {len(result.updated)} updated")
            for path in result.created:
                print(f"    + {path}")
            for path in result.updated:
                print(f"    ~ {path}")
            for text in result.contradictions:
                print(f"    ! {text}")
        print(client.usage.summary())
        if args.no_graph:
            return 0
        graph = GraphCommand()
        return graph.run(graph.defaults(args.wiki))


class QueryCommand(Command):
    name = "query"
    help = "answer a question from the wiki (AI)"

    def add_arguments(self, p: argparse.ArgumentParser) -> None:
        p.add_argument("question")
        p.add_argument("--save", action="store_true", help="keep the answer as a page in wiki/syntheses/")
        self.add_wiki_argument(p)
        self.add_ai_arguments(p)

    def run(self, args: argparse.Namespace) -> int:
        from constellations.ai import Asker

        client = self.client(args)
        asker = Asker(Wiki(args.wiki), client)
        answer = asker.ask(args.question)
        print(answer.answer)
        if answer.cited:
            print(f"\nPages used: {', '.join(answer.cited)}")
        if args.save:
            print(f"saved wiki/{asker.save(args.question, answer)}")
        print(client.usage.summary(), file=sys.stderr)
        return 0


class LintCommand(Command):
    name = "lint"
    help = "check the wiki: structure, plus contradictions and gaps (AI)"
    uses_ai = True

    def add_arguments(self, p: argparse.ArgumentParser) -> None:
        if self.uses_ai:
            p.add_argument("--no-ai", action="store_true", help="structure only, no AI")
        p.add_argument("--save", action="store_true", help="write wiki/lint-report.md")
        self.add_wiki_argument(p)
        if self.uses_ai:
            self.add_ai_arguments(p)

    def run(self, args: argparse.Namespace) -> int:
        from constellations.ai.lint import Linter

        ai = self.uses_ai and not args.no_ai
        client = self.client(args) if ai else None
        linter = Linter(Wiki(args.wiki), client)
        report = linter.check()
        print(report.to_markdown())
        if args.save:
            print(f"saved {linter.save(report)}")
        if client:
            print(client.usage.summary(), file=sys.stderr)
        return 0


class HealthCommand(LintCommand):
    name = "health"
    help = "check the wiki's structure (no AI, free)"
    uses_ai = False


COMMANDS: tuple[type[Command], ...] = (
    GraphCommand,
    WatchCommand,
    InitCommand,
    IngestCommand,
    QueryCommand,
    LintCommand,
    HealthCommand,
)
