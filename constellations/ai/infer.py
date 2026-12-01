"""AI-found links: relationships between notes that no note links yet."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel, Field

from constellations.ai.client import AIClient
from constellations.graph.models import EdgeKind, Graph, Node

SYSTEM = """You find relationships between notes in a personal knowledge base.
You get the list of every note (id, title, first lines) and then one note in full.
Name the other notes this note is genuinely related to but does not link yet: the same subject,
one builds on or explains the other, they disagree, or one is an example of the other.
Only use ids from the list. Leave out weak or merely topical matches. Return at most 8.
For each, say the relationship in a short phrase (under 12 words) and how sure you are:
confidence 0.9 or more for clear, direct connections, 0.7-0.9 for likely ones, below 0.7 when unsure."""


class FoundLink(BaseModel):
    target_id: str
    relationship: str
    confidence: float = Field(ge=0, le=1)


class FoundLinks(BaseModel):
    links: list[FoundLink]


class LinkFinder:
    """Adds AI-found edges to a graph. Answers are cached by note text, so reruns only ask about changed notes."""

    SURE = 0.7  # at or above: INFERRED, below: AMBIGUOUS

    def __init__(self, client: AIClient, cache_file: str | Path, min_confidence: float = 0.5) -> None:
        self.client = client
        self.cache_file = Path(cache_file)
        self.min_confidence = min_confidence

    @property
    def min_confidence(self) -> float:
        """Links the AI is less sure about than this are not kept."""
        return self._min_confidence

    @min_confidence.setter
    def min_confidence(self, value: float) -> None:
        if not 0 <= value <= 1:
            raise ValueError("min_confidence must be between 0 and 1")
        self._min_confidence = value

    def pending(self, graph: Graph) -> list[Node]:
        """Notes the AI has not been asked about in their current form."""
        cache = self._load()
        return [
            n for n in graph.notes() if n.body.strip() and cache.get(n.id, {}).get("hash") != self.fingerprint(n.body)
        ]

    def run(self, graph: Graph, progress: Callable[[int, int, Node], None] | None = None) -> int:
        """Ask about pending notes, then add every cached link to the graph. Returns links added."""
        notes = graph.notes()
        cache = self._load()
        todo = self.pending(graph)
        catalogue = self._catalogue(notes)
        valid = {n.id for n in notes}
        for i, note in enumerate(todo, 1):
            if progress:
                progress(i, len(todo), note)
            answer = self.client.ask(
                self._prompt(graph, note), FoundLinks, system=SYSTEM, context=catalogue, effort="medium"
            )
            cache[note.id] = {
                "hash": self.fingerprint(note.body),
                "links": [link.model_dump() for link in answer.links if link.target_id in valid],
            }
            self._save(cache)  # after every note, so an interrupted run keeps what it paid for

        before = graph.stats.ai_links
        for source, entry in cache.items():
            if source not in valid:
                continue
            for link in entry.get("links", []):
                found = FoundLink.model_validate(link)
                if found.confidence < self.min_confidence or found.target_id not in valid:
                    continue
                kind = EdgeKind.INFERRED if found.confidence >= self.SURE else EdgeKind.AMBIGUOUS
                graph.add_edge(source, found.target_id, kind, found.confidence, found.relationship)
        return graph.stats.ai_links - before

    # ---------------------------------------------------------------- helpers

    @staticmethod
    def fingerprint(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    @staticmethod
    def _catalogue(notes: list[Node]) -> str:
        lines = [f"- id: {n.id} | {n.label} | {n.excerpt[:160]}" for n in sorted(notes, key=lambda n: n.id)]
        return "All notes:\n" + "\n".join(lines)

    @staticmethod
    def _prompt(graph: Graph, note: Node) -> str:
        linked = sorted(nid for nid in graph.adjacency(include_ai=False)[note.id] if nid in graph.nodes)
        return (
            f"Note id: {note.id}\nTitle: {note.label}\nAlready linked to: {', '.join(linked) or 'nothing'}\n\n"
            f"{note.body}"
        )

    def _load(self) -> dict[str, dict]:
        try:
            return json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save(self, cache: dict[str, dict]) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        self.cache_file.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
