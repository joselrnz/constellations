"""Turn a source file into wiki pages: a source summary plus the entities and concepts it mentions."""

from __future__ import annotations

import shutil
from pathlib import Path

from pydantic import BaseModel, Field

from constellations.ai.client import AIClient, AIError
from constellations.ai.pages import WIKI_RULES, PagePicker
from constellations.wiki import PageType, Wiki, WikiPage

SYSTEM = f"""You maintain a wiki built from sources the owner adds.
{WIKI_RULES}

For a new source, write:
1. A source page. Body sections: ## Summary (2-4 sentences), ## Key points (bullets), ## Quotes (only short
   verbatim quotes that matter), ## Connections ([[Page]] - how it relates), ## Contradictions (claims that
   conflict with existing pages, naming them; leave the section out when there are none).
2. Entity and concept pages for what the source is about. When a page already exists you are given its full
   text: return the whole updated page, keeping what is still true and adding what the source adds.
   Do not create a page for something mentioned only in passing.
3. An updated overview of the whole wiki when the source changes the big picture; otherwise an empty string.
Every page gets a one-line summary. Link generously between pages with [[exact titles]]."""


class PageDraft(BaseModel):
    title: str
    type: PageType = Field(description="entity or concept")
    summary: str
    tags: list[str]
    body: str = Field(description="Markdown without frontmatter and without a top-level # title")


class SourceDraft(BaseModel):
    title: str
    summary: str
    tags: list[str]
    body: str


class IngestPlan(BaseModel):
    source: SourceDraft
    pages: list[PageDraft]
    overview: str = Field(description="new overview body, or empty when unchanged")
    contradictions: list[str]


class IngestResult(BaseModel):
    source: str
    created: list[str]
    updated: list[str]
    contradictions: list[str]


class Ingester:
    """Ingester(Wiki("my-wiki"), AIClient()).ingest("paper.pdf") -> IngestResult"""

    def __init__(self, wiki: Wiki, client: AIClient) -> None:
        self.wiki = wiki.require()
        self.client = client

    def ingest(self, file: str | Path) -> IngestResult:
        file = Path(file).expanduser().resolve()
        text = SourceReader().read(file)
        raw = self._keep_raw(file)
        pages = self.wiki.pages()
        overview = next((p for p in pages if p.type is PageType.OVERVIEW), None)
        related = PagePicker(self.client, self.wiki).pick(
            [p for p in pages if p.type is not PageType.OVERVIEW],
            f"A new source is being added: {file.name}\n\n{text[:6000]}",
        )
        plan = self.client.ask(
            f"New source ({raw}):\n\n{text}\n\n--- Current overview ---\n{overview.body if overview else '(none)'}"
            f"\n\n--- Existing pages that may need updating ---\n{PagePicker.as_text(related)}",
            IngestPlan,
            system=SYSTEM,
            context=f"Page catalogue:\n{self.wiki.catalogue(pages)}",
        )
        return self._apply(plan, raw)

    # ---------------------------------------------------------------- steps

    def _keep_raw(self, file: Path) -> str:
        """Sources live in raw/; one from elsewhere is copied there first. Returns its wiki-relative name."""
        raw_dir = self.wiki.raw_dir
        try:
            return file.relative_to(self.wiki.root).as_posix()
        except ValueError:
            raw_dir.mkdir(parents=True, exist_ok=True)
            target = raw_dir / file.name
            if not target.exists():
                shutil.copy2(file, target)
            return target.relative_to(self.wiki.root).as_posix()

    def _apply(self, plan: IngestPlan, raw: str) -> IngestResult:
        created: list[str] = []
        updated: list[str] = []

        def store(page: WikiPage) -> None:
            existing = self.wiki.find(page.title)
            if existing:
                page.path = existing.path
                page.sources = sorted(set(existing.sources) | set(page.sources))
                page.tags = sorted(set(existing.tags) | set(page.tags))
            self.wiki.save(page)
            (updated if existing else created).append(page.path)

        source = plan.source
        store(
            WikiPage(
                title=source.title,
                type=PageType.SOURCE,
                summary=source.summary,
                tags=source.tags,
                sources=[raw],
                body=source.body,
            )
        )
        for draft in plan.pages:
            kind = draft.type if draft.type in (PageType.ENTITY, PageType.CONCEPT) else PageType.CONCEPT
            store(
                WikiPage(
                    title=draft.title,
                    type=kind,
                    summary=draft.summary,
                    tags=draft.tags,
                    sources=[source.title],
                    body=draft.body,
                )
            )
        if plan.overview.strip():
            overview = self.wiki.read("overview.md") or WikiPage(title="Overview", type=PageType.OVERVIEW)
            overview.body = plan.overview
            overview.summary = overview.summary or "The big picture across all sources"
            self.wiki.save(overview)
            updated.append(overview.path)

        self.wiki.rebuild_index()
        details = "\n".join(
            [
                f"Source: `{raw}`",
                f"Created: {', '.join(created) or 'nothing'}",
                f"Updated: {', '.join(updated) or 'nothing'}",
            ]
            + [f"Contradiction: {c}" for c in plan.contradictions]
        )
        self.wiki.log("ingest", source.title, details)
        return IngestResult(source=source.title, created=created, updated=updated, contradictions=plan.contradictions)


class SourceReader:
    """Text files are read as they are; PDFs, Office files and the rest are converted with markitdown."""

    TEXT_SUFFIXES = frozenset({".md", ".markdown", ".txt", ".rst", ".csv", ".json", ".yaml", ".yml", ".html", ".xml"})

    def read(self, file: Path) -> str:
        if not file.is_file():
            raise FileNotFoundError(f"no such file: {file}")
        if file.suffix.lower() in self.TEXT_SUFFIXES:
            return file.read_text(encoding="utf-8", errors="replace")
        try:
            from markitdown import MarkItDown
        except ImportError as exc:
            raise AIError(f"{file.suffix} files need markitdown: pip install 'constellations[convert]'") from exc
        return MarkItDown().convert(str(file)).text_content
