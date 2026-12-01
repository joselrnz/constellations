"""Data models: what a note contains and what the graph is made of."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

ROOT_FOLDER = "(top level)"


class LinkStyle(StrEnum):
    WIKI = "wiki"  # [[Note]]
    PATH = "path"  # [text](note.md) or [label]: note.md


class NodeKind(StrEnum):
    NOTE = "note"
    FILE = "file"
    MISSING = "missing"
    TAG = "tag"
    HEADING = "heading"


class EdgeKind(StrEnum):
    LINK = "link"  # written in the note
    EMBED = "embed"  # ![[file]]
    TAG = "tag"
    HEADING = "heading"
    INFERRED = "inferred"  # found by the AI, confident
    AMBIGUOUS = "ambiguous"  # found by the AI, unsure
    MENTION = "mention"  # the note names the other one in plain text but does not link it

    @property
    def is_ai(self) -> bool:
        return self in (EdgeKind.INFERRED, EdgeKind.AMBIGUOUS)

    @property
    def is_written(self) -> bool:
        return self in (EdgeKind.LINK, EdgeKind.EMBED)


class BuildOptions(BaseModel):
    """What to put in the graph besides notes and the links between them."""

    model_config = ConfigDict(frozen=True)

    tags: bool = False  # a node for each #tag
    headings: bool = False  # a node for each heading inside a note
    all_files: bool = False  # every file in the folder, not only linked ones
    unresolved: bool = True  # links to notes that do not exist
    hidden: bool = False  # hidden files and folders (.obsidian, .git, ...)
    text: bool = True  # keep each note's Markdown so the page can show it
    mentions: bool = True  # find notes that name another note without linking it
    exclude: tuple[str, ...] = ()  # file names to leave out (e.g. log.md)


# ---------------------------------------------------------------- parsed notes


class Link(BaseModel):
    model_config = ConfigDict(frozen=True)

    style: LinkStyle
    target: str = Field(min_length=1)
    embed: bool = False


class Heading(BaseModel):
    model_config = ConfigDict(frozen=True)

    level: int = Field(ge=1, le=6)
    text: str


class Note(BaseModel):
    """One Markdown file, as read from disk."""

    path: str
    title: str
    type: str = ""  # frontmatter `type:` (source, entity, concept, ...)
    aliases: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    headings: list[Heading] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    excerpt: str = ""
    words: int = Field(default=0, ge=0)
    body: str = ""  # Markdown without the frontmatter

    @staticmethod
    def top_folder(path: str) -> str:
        """First folder of a vault path, or ROOT_FOLDER for files at the top."""
        return path.split("/", 1)[0] if "/" in path else ROOT_FOLDER

    @property
    def folder(self) -> str:
        return self.top_folder(self.path)


# ---------------------------------------------------------------- graph


class Node(BaseModel):
    id: str
    label: str
    kind: NodeKind
    path: str = ""
    folder: str = ""
    type: str = ""
    tags: list[str] = Field(default_factory=list)
    excerpt: str = ""
    words: int = 0
    body: str = ""

    @classmethod
    def for_note(cls, note: Note, with_text: bool = True) -> Node:
        return cls(
            id=note.path,
            label=note.title,
            kind=NodeKind.NOTE,
            path=note.path,
            folder=note.folder,
            type=note.type,
            tags=note.tags,
            excerpt=note.excerpt,
            words=note.words,
            body=note.body if with_text else "",
        )

    @classmethod
    def for_file(cls, path: str) -> Node:
        return cls(id=path, label=path.rsplit("/", 1)[-1], kind=NodeKind.FILE, path=path, folder=Note.top_folder(path))

    @classmethod
    def for_missing(cls, name: str) -> Node:
        return cls(id=f"missing:{name.lower()}", label=name, kind=NodeKind.MISSING, folder="Unresolved")

    @classmethod
    def for_tag(cls, tag: str) -> Node:
        return cls(id=f"tag:{tag}", label=f"#{tag}", kind=NodeKind.TAG, folder="Tags")

    @classmethod
    def for_heading(cls, note: Note, index: int, heading: Heading) -> Node:
        return cls(
            id=f"{note.path}#{index}", label=heading.text, kind=NodeKind.HEADING, path=note.path, folder=note.folder
        )


class Edge(BaseModel):
    model_config = ConfigDict(frozen=True)

    source: str
    target: str
    kind: EdgeKind
    confidence: float = Field(default=1.0, ge=0, le=1)
    relationship: str = ""  # why the AI linked them


class GraphStats(BaseModel):
    notes: int = 0
    files: int = 0
    tags: int = 0
    headings: int = 0
    missing: int = 0
    links: int = 0
    ai_links: int = 0
    mentions: int = 0
    unresolved_links: int = 0

    def summary(self) -> str:
        text = f"{self.notes} notes, {self.links} links"
        if self.ai_links:
            text += f", {self.ai_links} AI-found links"
        if self.mentions:
            text += f", {self.mentions} unlinked mentions"
        if self.files:
            text += f", {self.files} linked files"
        if self.unresolved_links:
            text += f", {self.unresolved_links} unresolved links"
        return text


class Graph(BaseModel):
    """Nodes keyed by id plus one directed edge per (source, target) pair."""

    root: Path | None = None  # the notes folder the graph was read from
    nodes: dict[str, Node] = Field(default_factory=dict)
    unresolved_links: int = 0
    _edges: dict[tuple[str, str], Edge] = PrivateAttr(default_factory=dict)

    def add_node(self, node: Node) -> Node:
        """Add a node unless one with the same id exists; return the stored node."""
        return self.nodes.setdefault(node.id, node)

    def add_edge(
        self, source: str, target: str, kind: EdgeKind, confidence: float = 1.0, relationship: str = ""
    ) -> None:
        """A written link beats an embed; both beat mentions and AI-found links; a mention beats the AI."""
        if source == target:
            return
        old = self._edges.get((source, target))
        if kind is EdgeKind.MENTION:
            if old or self.has_link(source, target):
                return
        elif kind.is_ai:
            reverse = self._edges.get((target, source))
            if self.has_link(source, target) or any(e and e.confidence >= confidence for e in (old, reverse)):
                return
            self._edges.pop((target, source), None)  # keep one AI link per pair
        elif old and old.kind is EdgeKind.LINK:
            return
        self._edges[(source, target)] = Edge(
            source=source, target=target, kind=kind, confidence=confidence, relationship=relationship
        )

    def has_link(self, a: str, b: str) -> bool:
        """True when a written link or embed joins a and b in either direction."""
        return any(e is not None and e.kind.is_written for e in (self._edges.get((a, b)), self._edges.get((b, a))))

    @property
    def edges(self) -> list[Edge]:
        return list(self._edges.values())

    def adjacency(self, include_ai: bool = True, include_mentions: bool = False) -> dict[str, set[str]]:
        """Undirected neighbours of every node. Mentions are suggestions, so they are left out by default."""
        adj: dict[str, set[str]] = {nid: set() for nid in self.nodes}
        for (s, t), edge in self._edges.items():
            if edge.kind is EdgeKind.MENTION and not include_mentions:
                continue
            if include_ai or not edge.kind.is_ai:
                adj[s].add(t)
                adj[t].add(s)
        return adj

    def notes(self) -> list[Node]:
        return [n for n in self.nodes.values() if n.kind is NodeKind.NOTE]

    @property
    def stats(self) -> GraphStats:
        counts = {kind: 0 for kind in NodeKind}
        for node in self.nodes.values():
            counts[node.kind] += 1
        kinds = [e.kind for e in self._edges.values()]
        return GraphStats(
            notes=counts[NodeKind.NOTE],
            files=counts[NodeKind.FILE],
            tags=counts[NodeKind.TAG],
            headings=counts[NodeKind.HEADING],
            missing=counts[NodeKind.MISSING],
            links=sum(k in (EdgeKind.LINK, EdgeKind.EMBED) for k in kinds),
            ai_links=sum(k.is_ai for k in kinds),
            mentions=sum(k is EdgeKind.MENTION for k in kinds),
            unresolved_links=self.unresolved_links,
        )

    def __len__(self) -> int:
        return len(self.nodes)
