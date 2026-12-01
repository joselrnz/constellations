"""Read a vault and assemble the Graph."""

from __future__ import annotations

import posixpath
import sys
from pathlib import Path
from typing import Any

from constellations.graph.mentions import MentionFinder
from constellations.graph.models import BuildOptions, EdgeKind, Graph, Node, Note
from constellations.graph.parser import MarkdownParser
from constellations.graph.vault import Vault


class GraphBuilder:
    """GraphBuilder("notes", BuildOptions(tags=True)).build() -> Graph"""

    def __init__(
        self,
        root: str | Path,
        options: BuildOptions | dict[str, Any] | None = None,
        parser: MarkdownParser | None = None,
    ) -> None:
        self.root = Path(root)
        self.options = options or BuildOptions()
        self.parser = parser or MarkdownParser()

    @property
    def options(self) -> BuildOptions:
        return self._options

    @options.setter
    def options(self, value: BuildOptions | dict[str, Any]) -> None:
        self._options = value if isinstance(value, BuildOptions) else BuildOptions.model_validate(value)

    def build(self) -> Graph:
        vault = Vault(self.root, include_hidden=self.options.hidden)
        notes = self._read_notes(vault)
        for note in notes:
            vault.add_aliases(note.path, note.aliases)

        graph = Graph(root=vault.root)
        self._left_out = {p for p in vault.notes if p not in {n.path for n in notes}}
        for note in notes:
            graph.add_node(Node.for_note(note, with_text=self.options.text))
        for note in notes:
            self._add_links(graph, vault, note)
            if self.options.tags:
                self._add_tags(graph, note)
            if self.options.headings:
                self._add_headings(graph, note)
        if self.options.mentions:
            MentionFinder().add_to(graph, notes)
        if self.options.all_files:
            for path in vault.files:
                graph.add_node(Node.for_file(path))
        return graph

    # ---------------------------------------------------------------- steps

    def read_notes(self) -> list[Note]:
        """Parse every note in the folder without building a graph."""
        return self._read_notes(Vault(self.root, include_hidden=self.options.hidden))

    def _read_notes(self, vault: Vault) -> list[Note]:
        notes = []
        skip = {name.lower() for name in self.options.exclude}
        for path in vault.notes:
            if path.rsplit("/", 1)[-1].lower() in skip:
                continue
            try:
                notes.append(self.parser.parse_file(vault.path_of(path), path))
            except OSError as exc:
                print(f"skipped {path}: {exc}", file=sys.stderr)
        return notes

    def _add_links(self, graph: Graph, vault: Vault, note: Note) -> None:
        for link in note.links:
            found = vault.resolve(link, note.path)
            if found.target in self._left_out:
                continue
            if found.target:
                if found.target not in graph.nodes:
                    graph.add_node(Node.for_file(found.target))
                graph.add_edge(note.path, found.target, EdgeKind.EMBED if link.embed else EdgeKind.LINK)
            elif found.missing:
                graph.unresolved_links += 1
                if self.options.unresolved:
                    name = posixpath.splitext(posixpath.basename(link.target.replace("\\", "/")))[0] or link.target
                    missing = graph.add_node(Node.for_missing(name))
                    graph.add_edge(note.path, missing.id, EdgeKind.LINK)

    @staticmethod
    def _add_tags(graph: Graph, note: Note) -> None:
        for tag in note.tags:
            graph.add_edge(note.path, graph.add_node(Node.for_tag(tag)).id, EdgeKind.TAG)

    @staticmethod
    def _add_headings(graph: Graph, note: Note) -> None:
        stack: list[tuple[int, str]] = []  # (level, node id) of the open headings
        for index, heading in enumerate(note.headings):
            if index == 0 and heading.level == 1 and heading.text == note.title:
                continue  # the title heading is the note itself
            node = graph.add_node(Node.for_heading(note, index, heading))
            while stack and stack[-1][0] >= heading.level:
                stack.pop()
            graph.add_edge(stack[-1][1] if stack else note.path, node.id, EdgeKind.HEADING)
            stack.append((heading.level, node.id))
