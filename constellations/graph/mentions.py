"""Unlinked mentions: a note names another note in plain text but does not link it. No AI needed."""

from __future__ import annotations

import re
from collections import defaultdict

from pydantic import BaseModel

from constellations.graph.models import EdgeKind, Graph, Note
from constellations.graph.parser import MarkdownParser


class Mention(BaseModel):
    source: str  # note that names the other one
    target: str  # note that is named
    name: str  # the words that matched
    context: str  # the sentence around the first match


class MentionFinder:
    """MentionFinder().add_to(graph, notes) -> number of mention edges added.

    A name is a note's title or one of its aliases. Names shorter than
    `min_length`, generic words (index, readme, notes, ...) and names shared by several
    notes are skipped, so a mention always points at exactly one note.
    """

    GENERIC = frozenset(
        {
            "index",
            "readme",
            "notes",
            "note",
            "overview",
            "todo",
            "draft",
            "inbox",
            "log",
            "home",
            "untitled",
            "summary",
            "changelog",
            "license",
            "contributing",
            "docs",
            "about",
            "misc",
            "default",
            "agents",
            "claude",
            "examples",
            "example",
            "usage",
            "setup",
            "install",
        }
    )
    LINK_SYNTAX = re.compile(
        r"!?\[\[[^\]]*\]\]|!?\[[^\]]*\]\([^)]*\)|^\s{0,3}\[[^\]]+\]:.*$|https?://\S+|<[^>]+>", re.M
    )

    def __init__(self, min_length: int = 4, per_note: int = 20, context: int = 70) -> None:
        self.min_length = min_length
        self.per_note = per_note
        self.context = context
        self._parser = MarkdownParser()

    @property
    def min_length(self) -> int:
        """Shortest name that counts as a mention."""
        return self._min_length

    @min_length.setter
    def min_length(self, value: int) -> None:
        if value < 2:
            raise ValueError("min_length must be at least 2")
        self._min_length = value

    @property
    def per_note(self) -> int:
        """Most mentions kept for one note (the earliest in the text)."""
        return self._per_note

    @per_note.setter
    def per_note(self, value: int) -> None:
        if value < 1:
            raise ValueError("per_note must be at least 1")
        self._per_note = value

    # ---------------------------------------------------------------- public

    def find(self, graph: Graph, notes: list[Note]) -> list[Mention]:
        names = self._names(notes)
        if not names:
            return []
        # Several words: any capitalisation. One word: only as the title writes it ("Docker", not "docker").
        multi = [n for n, (_, written) in names.items() if " " in written]
        single = [written for _, written in names.values() if " " not in written]
        patterns = [self._pattern(multi, re.I), self._pattern(single, 0)]
        lookup = {written: path for path, written in names.values()} | {n: p for n, (p, _) in names.items()}
        found: list[Mention] = []
        for note in notes:
            text = self._plain_text(note)
            seen: set[str] = set()
            matches = sorted((m for p in patterns if p for m in p.finditer(text)), key=lambda m: m.start())
            for match in matches:
                target = lookup.get(match.group(1)) or lookup.get(match.group(1).lower())
                if not target or target == note.path or target in seen or graph.has_link(note.path, target):
                    continue
                seen.add(target)
                found.append(
                    Mention(
                        source=note.path,
                        target=target,
                        name=match.group(1),
                        context=self._snippet(text, match.start(), match.end()),
                    )
                )
                if len(seen) >= self.per_note:
                    break
        return found

    def add_to(self, graph: Graph, notes: list[Note]) -> int:
        before = graph.stats.mentions
        for mention in self.find(graph, notes):
            graph.add_edge(mention.source, mention.target, EdgeKind.MENTION, relationship=mention.context)
        return graph.stats.mentions - before

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def _pattern(names: list[str], flags: int) -> re.Pattern[str] | None:
        if not names:
            return None
        alternatives = "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
        return re.compile(r"(?<![\w\-/])(" + alternatives + r")(?![\w\-])", flags)

    def _names(self, notes: list[Note]) -> dict[str, tuple[str, str]]:
        """lower-case name -> (note path, name as written), for names that point at exactly one note."""
        owners: dict[str, set[str]] = defaultdict(set)
        written: dict[str, str] = {}
        for note in notes:
            # Titles and aliases only: file names like SUPPORT.md or SECURITY.md are ordinary words.
            for name in {note.title, *note.aliases}:
                name = re.sub(r"\s+", " ", name).strip()
                key = name.lower()
                if len(key) >= self.min_length and key not in self.GENERIC and not key.isdigit():
                    owners[key].add(note.path)
                    written.setdefault(key, name)
        return {key: (next(iter(paths)), written[key]) for key, paths in owners.items() if len(paths) == 1}

    def _plain_text(self, note: Note) -> str:
        text = "\n".join(self._parser.strip_code(note.body))
        return self.LINK_SYNTAX.sub(" ", text)

    def _snippet(self, text: str, start: int, end: int) -> str:
        """The words around a match, from its own line only (so no heading above it sneaks in)."""
        line_start = text.rfind("\n", 0, start) + 1
        line_end = text.find("\n", end)
        line_end = len(text) if line_end < 0 else line_end
        left = max(line_start, start - self.context)
        right = min(line_end, end + self.context)
        snippet = re.sub(r"\s+", " ", text[left:right]).strip()
        snippet = re.sub(r"^([#>*\-]+\s*)+", "", snippet)
        return ("…" if left > line_start else "") + snippet + ("…" if right < line_end else "")
