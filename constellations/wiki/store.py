"""A Constellations wiki: raw sources in, linked Markdown pages out.

my-wiki/
  raw/            sources you add (never changed)
  wiki/
    index.md      every page by type (rebuilt, never hand-edited)
    log.md        what happened, newest last
    overview.md   the big picture across all sources
    sources/      one page per source
    entities/     people, companies, projects, products
    concepts/     ideas, methods, theories
    syntheses/    saved answers to questions
  graph/          the graph page and report
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from constellations.wiki.models import META_FILES, PageType, WikiPage


class Wiki:
    """Wiki("my-wiki").init(); then pages(), save(page), rebuild_index(), log(...)."""

    def __init__(self, root: str | Path = ".") -> None:
        self._root = Path(root).expanduser().resolve()

    @property
    def root(self) -> Path:
        return self._root

    @property
    def raw_dir(self) -> Path:
        return self._root / "raw"

    @property
    def pages_dir(self) -> Path:
        return self._root / "wiki"

    @property
    def graph_dir(self) -> Path:
        return self._root / "graph"

    @property
    def index_file(self) -> Path:
        return self.pages_dir / "index.md"

    @property
    def log_file(self) -> Path:
        return self.pages_dir / "log.md"

    def exists(self) -> bool:
        return self.pages_dir.is_dir()

    def require(self) -> Wiki:
        if not self.exists():
            raise FileNotFoundError(f"no wiki at {self._root} (run: constellations init {self._root})")
        return self

    def init(self) -> list[Path]:
        """Create the folders and starter files that are missing; return what was created."""
        created = []
        for folder in [
            self.raw_dir,
            self.graph_dir,
            self.pages_dir,
            *(self.pages_dir / t.folder for t in PageType if t.folder),
        ]:
            if not folder.exists():
                folder.mkdir(parents=True)
                created.append(folder)
        if not (self.pages_dir / "overview.md").exists():
            created.append(
                self.save(
                    WikiPage(
                        title="Overview",
                        type=PageType.OVERVIEW,
                        summary="The big picture across all sources",
                        body="# Overview\n\nNothing ingested yet.",
                    )
                )
            )
        if not self.log_file.exists():
            self.log_file.write_text(
                "# Log\n\nWhat happened to this wiki, newest last.\n", encoding="utf-8", newline="\n"
            )
            created.append(self.log_file)
        if not self.index_file.exists():
            self.rebuild_index()
            created.append(self.index_file)
        return created

    # ---------------------------------------------------------------- pages

    def pages(self) -> list[WikiPage]:
        found = []
        for file in sorted(self.pages_dir.rglob("*.md")):
            if file.name in META_FILES:
                continue
            path = file.relative_to(self.pages_dir).as_posix()
            found.append(WikiPage.from_markdown(file.read_text(encoding="utf-8", errors="replace"), path))
        return found

    def find(self, title: str) -> WikiPage | None:
        wanted = title.strip().lower()
        return next((p for p in self.pages() if p.title.lower() == wanted), None)

    def read(self, path: str) -> WikiPage | None:
        file = self.pages_dir / path
        if not file.is_file():
            return None
        return WikiPage.from_markdown(file.read_text(encoding="utf-8", errors="replace"), path)

    def save(self, page: WikiPage) -> Path:
        page.path = page.path or page.default_path
        file = self.pages_dir / page.path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(page.to_markdown(), encoding="utf-8", newline="\n")
        return file

    def catalogue(self, pages: list[WikiPage] | None = None) -> str:
        """One line per page, for prompts: title, type, path and summary."""
        pages = self.pages() if pages is None else pages
        if not pages:
            return "The wiki has no pages yet."
        return "\n".join(f"- [[{p.title}]] ({p.type.value}, {p.path}): {p.summary}" for p in pages)

    # ---------------------------------------------------------------- index and log

    def rebuild_index(self) -> Path:
        pages = self.pages()
        lines = ["# Index", "", "Every page in this wiki. Rebuilt by Constellations; edits here are overwritten.", ""]
        for kind in PageType:
            group = sorted((p for p in pages if p.type is kind), key=lambda p: p.title.lower())
            if not group:
                continue
            lines += [f"## {kind.heading}", ""]
            lines += [f"- [[{p.title}]]" + (f": {p.summary}" if p.summary else "") for p in group]
            lines.append("")
        self.index_file.parent.mkdir(parents=True, exist_ok=True)
        self.index_file.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")
        return self.index_file

    def log(self, operation: str, title: str, details: str = "") -> None:
        """Append `## [YYYY-MM-DD] operation | title` (grep-able, newest last)."""
        entry = f"\n## [{date.today().isoformat()}] {operation} | {title}\n"
        if details.strip():
            entry += "\n" + details.strip() + "\n"
        with self.log_file.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(entry)

    def logged_sources(self) -> set[str]:
        if not self.log_file.exists():
            return set()
        text = self.log_file.read_text(encoding="utf-8", errors="replace")
        return {m.group(1).strip().lower() for m in re.finditer(r"^## \[[^\]]+\] ingest \| (.+)$", text, re.M)}
