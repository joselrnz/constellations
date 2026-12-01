"""Choosing which wiki pages the AI should read for a task, and handing them over as text."""

from __future__ import annotations

from pydantic import BaseModel

from constellations.ai.client import AIClient
from constellations.wiki import Wiki, WikiPage

WIKI_RULES = """Pages are Markdown with [[Page Title]] wikilinks to other pages by exact title.
Entities are people, companies, projects and products; concepts are ideas, methods and theories.
Write plainly and concretely. Never invent facts the sources do not support."""


class PagePicks(BaseModel):
    paths: list[str]


class PagePicker:
    """PagePicker(client, wiki).pick(pages, "Question: ...") -> the pages worth reading, in full."""

    def __init__(self, client: AIClient, wiki: Wiki, limit: int = 12) -> None:
        self.client = client
        self.wiki = wiki
        self.limit = limit

    @property
    def limit(self) -> int:
        """Most pages handed to the AI for one task."""
        return self._limit

    @limit.setter
    def limit(self, value: int) -> None:
        if value < 1:
            raise ValueError("limit must be at least 1")
        self._limit = value

    def pick(self, pages: list[WikiPage], task: str) -> list[WikiPage]:
        if not pages:
            return []
        picks = self.client.ask(
            f"{task}\n\nWhich existing pages should be read for this? Give at most {self.limit} paths from the "
            "catalogue, most relevant first. Give none if nothing is relevant.",
            PagePicks,
            system=f"You maintain a wiki.\n{WIKI_RULES}",
            context=f"Page catalogue:\n{self.wiki.catalogue(pages)}",
            effort="low",
        )
        by_path = {p.path: p for p in pages}
        return [by_path[p] for p in dict.fromkeys(picks.paths) if p in by_path][: self.limit]

    @staticmethod
    def as_text(pages: list[WikiPage]) -> str:
        return "\n\n".join(f"=== {p.path} ({p.type.value}) ===\n# {p.title}\n{p.body}" for p in pages) or "(none)"
