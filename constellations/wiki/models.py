"""Wiki pages: their types, frontmatter and file names."""

from __future__ import annotations

import json
import re
from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from constellations.graph.parser import MarkdownParser


class PageType(StrEnum):
    SOURCE = "source"
    ENTITY = "entity"
    CONCEPT = "concept"
    SYNTHESIS = "synthesis"
    OVERVIEW = "overview"

    @property
    def folder(self) -> str:
        return {
            "source": "sources",
            "entity": "entities",
            "concept": "concepts",
            "synthesis": "syntheses",
            "overview": "",
        }[self.value]

    @property
    def heading(self) -> str:
        return {
            "source": "Sources",
            "entity": "Entities",
            "concept": "Concepts",
            "synthesis": "Syntheses",
            "overview": "Overview",
        }[self.value]


META_FILES = frozenset({"index.md", "log.md", "lint-report.md"})
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f#^\[\]]')


class WikiPage(BaseModel):
    title: str
    type: PageType
    summary: str = ""
    tags: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    updated: date = Field(default_factory=date.today)
    body: str = ""
    path: str = ""  # relative to wiki/

    @field_validator("title")
    @classmethod
    def _title_not_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a page needs a title")
        return value.strip()

    @staticmethod
    def file_name(title: str) -> str:
        """A page's file name is its title, so [[Title]] finds it."""
        name = re.sub(r"\s+", " ", _UNSAFE.sub(" ", title)).strip(" .")
        return (name or "untitled")[:120] + ".md"

    @property
    def default_path(self) -> str:
        if self.type is PageType.OVERVIEW:
            return "overview.md"
        return f"{self.type.folder}/{self.file_name(self.title)}"

    def to_markdown(self) -> str:
        quote = lambda s: json.dumps(s, ensure_ascii=False)
        front = [
            "---",
            f"title: {quote(self.title)}",
            f"type: {self.type.value}",
            f"summary: {quote(self.summary)}",
            f"tags: [{', '.join(quote(t) for t in self.tags)}]",
            f"sources: [{', '.join(quote(s) for s in self.sources)}]",
            f"updated: {self.updated.isoformat()}",
            "---",
        ]
        return "\n".join(front) + "\n\n" + self.body.strip() + "\n"

    @classmethod
    def from_markdown(cls, text: str, path: str) -> WikiPage:
        meta, body = MarkdownParser().split_frontmatter(text)
        try:
            kind = PageType(str(meta.get("type", "")).lower())
        except ValueError:
            kind = PageType.CONCEPT
        updated = meta.get("updated") or meta.get("last_updated")
        return cls(
            title=str(meta.get("title") or Path(path).stem),
            type=kind,
            summary=str(meta.get("summary") or ""),
            tags=[str(t) for t in meta.get("tags") or []],
            sources=[str(s) for s in meta.get("sources") or []],
            updated=date.fromisoformat(str(updated)) if updated else date.today(),
            body=body.strip(),
            path=path,
        )
