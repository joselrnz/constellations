"""Check a wiki: structure without AI (health), content with AI (contradictions, stale pages, gaps)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from pydantic import BaseModel, Field

from constellations.ai.client import AIClient
from constellations.ai.pages import WIKI_RULES
from constellations.graph.builder import GraphBuilder
from constellations.graph.models import BuildOptions, EdgeKind, NodeKind
from constellations.wiki import META_FILES, PageType, Wiki

SYSTEM = f"""You review a wiki for problems in its content.
{WIKI_RULES}
Report only real problems you can point to: claims that conflict between pages, pages that newer sources
have made out of date, and questions the wiki clearly cannot answer yet (each with the kind of source that
would answer it). An empty list is a good answer when there is nothing to report."""


class Contradiction(BaseModel):
    pages: list[str]
    description: str


class StalePage(BaseModel):
    page: str
    reason: str


class Gap(BaseModel):
    question: str
    suggested_source: str


class ContentFindings(BaseModel):
    contradictions: list[Contradiction]
    stale: list[StalePage]
    gaps: list[Gap]


class BrokenLink(BaseModel):
    name: str
    linked_from: list[str]


class LintReport(BaseModel):
    created: date = Field(default_factory=date.today)
    pages: int = 0
    empty: list[str] = Field(default_factory=list)  # nothing past the frontmatter
    broken: list[BrokenLink] = Field(default_factory=list)  # [[links]] to pages that do not exist
    orphans: list[str] = Field(default_factory=list)  # no other page links to them
    not_logged: list[str] = Field(default_factory=list)  # source pages with no ingest entry in the log
    content: ContentFindings | None = None  # only when the AI was asked

    @property
    def problems(self) -> int:
        count = len(self.empty) + len(self.broken) + len(self.orphans) + len(self.not_logged)
        if self.content:
            count += len(self.content.contradictions) + len(self.content.stale) + len(self.content.gaps)
        return count

    def to_markdown(self) -> str:
        found = "1 finding" if self.problems == 1 else f"{self.problems} findings"
        lines = ["# Lint report", "", f"{self.created.isoformat()}: {self.pages} pages, {found}.", ""]

        def section(title: str, rows: list[str]) -> None:
            lines.extend([f"## {title} ({len(rows)})", ""] + (rows or ["None."]) + [""])

        section("Pages with no content", [f"- `{p}`" for p in self.empty])
        section(
            "Links to pages that do not exist",
            [f"- [[{b.name}]], linked from {', '.join(b.linked_from)}" for b in self.broken],
        )
        section("Pages nothing links to", [f"- [[{p}]]" for p in self.orphans])
        section("Sources missing from the log", [f"- [[{p}]]" for p in self.not_logged])
        if self.content:
            section(
                "Contradictions",
                [f"- {', '.join(f'[[{p}]]' for p in c.pages)}: {c.description}" for c in self.content.contradictions],
            )
            section("Out of date", [f"- [[{s.page}]]: {s.reason}" for s in self.content.stale])
            section(
                "Questions the wiki cannot answer yet",
                [f"- {g.question} (would need: {g.suggested_source})" for g in self.content.gaps],
            )
        else:
            lines.append("Content was not checked (run lint without --no-ai to check it).")
        return "\n".join(lines).rstrip() + "\n"


class Linter:
    """Linter(Wiki("my-wiki")).check() for structure only; pass an AIClient to also check content."""

    def __init__(self, wiki: Wiki, client: AIClient | None = None) -> None:
        self.wiki = wiki.require()
        self.client = client

    def check(self) -> LintReport:
        pages = self.wiki.pages()
        report = LintReport(pages=len(pages))
        report.empty = [p.path for p in pages if len(p.body.strip()) < 20]

        graph = GraphBuilder(self.wiki.pages_dir, BuildOptions(text=False, exclude=tuple(META_FILES))).build()
        inbound: dict[str, set[str]] = defaultdict(set)
        missing: dict[str, set[str]] = defaultdict(set)
        for edge in graph.edges:
            if edge.kind is not EdgeKind.LINK:
                continue
            source, target = graph.nodes[edge.source], graph.nodes[edge.target]
            if target.kind is NodeKind.MISSING:
                missing[target.label].add(source.label)
            else:
                inbound[target.id].add(edge.source)
        report.broken = [BrokenLink(name=name, linked_from=sorted(by)) for name, by in sorted(missing.items())]
        report.orphans = sorted(n.label for n in graph.notes() if not inbound[n.id] and n.id != "overview.md")
        logged = self.wiki.logged_sources()
        report.not_logged = sorted(
            p.title for p in pages if p.type is PageType.SOURCE and p.title.lower() not in logged
        )

        if self.client and pages:
            text = "\n\n".join(f"=== [[{p.title}]] ({p.type.value}, updated {p.updated}) ===\n{p.body}" for p in pages)
            report.content = self.client.ask(f"Review this wiki:\n\n{text}", ContentFindings, system=SYSTEM)
        return report

    def save(self, report: LintReport) -> str:
        path = self.wiki.pages_dir / "lint-report.md"
        path.write_text(report.to_markdown(), encoding="utf-8", newline="\n")
        self.wiki.log("lint", f"{report.problems} findings", f"Saved: `wiki/{path.name}`")
        return str(path)
