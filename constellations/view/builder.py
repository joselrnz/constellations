"""Turn a Graph into what a page draws: positions, sizes, colours, legends."""

from __future__ import annotations

import math
import os
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

from constellations.graph.models import ROOT_FOLDER, EdgeKind, Graph, NodeKind
from constellations.layout import CommunityDetector, ForceLayout, Point
from constellations.view.models import COLOR_MODES, LegendItem, ViewData, ViewEdge, ViewNode
from constellations.view.palette import Palette

Grouper = Callable[[NodeKind, str], tuple[str, str]]


# ---------------------------------------------------------------- builder


class ViewBuilder:
    """ViewBuilder(graph, "My notes").build() -> ViewData"""

    TAIL_GROUPS = ("Other", "Unclustered", "Untyped", "Unresolved", "Tags")

    def __init__(
        self,
        graph: Graph,
        title: str = "Notes",
        out_dir: str | Path = ".",
        layout: ForceLayout | None = None,
        palette: Palette | None = None,
    ) -> None:
        self.graph = graph
        self.title = title
        self.out_dir = Path(out_dir)
        self.layout = layout or ForceLayout()
        self.palette = palette or Palette()

    @property
    def title(self) -> str:
        return self._title

    @title.setter
    def title(self, value: str) -> None:
        value = value.strip()
        if not value:
            raise ValueError("title must not be empty")
        self._title = value

    def build(self, previous: dict[str, Point] | None = None) -> ViewData:
        """`previous` maps node id to its position in an earlier build; those nodes stay put."""
        graph, root = self.graph, self.graph.root
        ids = list(graph.nodes)
        index = {nid: i for i, nid in enumerate(ids)}
        adjacency = graph.adjacency()
        edges = graph.edges
        pairs = [(index[e.source], index[e.target]) for e in edges if e.kind is not EdgeKind.MENTION]
        kept = {index[nid]: p for nid, p in (previous or {}).items() if nid in index}
        positions = self.layout.extend(kept, len(ids), pairs) if kept else self.layout.run(len(ids), pairs)
        folder_of = self._folder_namer()
        groupers = (self._folder_groups(folder_of), self._cluster_groups(ids, adjacency), self._type_groups())
        rank = {
            nid: r
            for r, nid in enumerate(
                sorted(
                    ids,
                    key=lambda i: (
                        -len(adjacency[i]),
                        graph.nodes[i].kind is not NodeKind.NOTE,
                        graph.nodes[i].label.lower(),
                    ),
                )
            )
        }

        nodes = []
        for nid in ids:
            node, degree, pos = graph.nodes[nid], len(adjacency[nid]), positions[index[nid]]
            folder = folder_of(node.path) if node.path else node.folder
            keys = (folder, nid, node.type)
            groups = [grouper(node.kind, key) for grouper, key in zip(groupers, keys, strict=True)]
            nodes.append(
                ViewNode(
                    id=nid,
                    label=node.label,
                    kind=node.kind,
                    path=node.path,
                    folder=folder,
                    type=node.type,
                    tags=node.tags,
                    excerpt=node.excerpt,
                    words=node.words,
                    body=node.body,
                    degree=degree,
                    x=round(pos.x, 1),
                    y=round(pos.y, 1),
                    r=self._radius(node.kind, degree),
                    group=tuple(g for g, _ in groups),
                    color=tuple(c for _, c in groups),
                    label_zoom=self._label_zoom(rank[nid], len(ids)),
                    href=self._href(root, node.path) if root and node.path else "",
                )
            )
        legend = {mode: self._legend(nodes, i) for i, mode in enumerate(COLOR_MODES)}
        if sum(1 for item in legend["type"] if item.name not in self.TAIL_GROUPS) < 2:
            legend.pop("type")  # no page types to colour by
        return ViewData(
            title=self.title,
            stats=graph.stats,
            nodes=nodes,
            legend=legend,
            edges=[
                ViewEdge(
                    source=index[e.source],
                    target=index[e.target],
                    kind=e.kind,
                    confidence=round(e.confidence, 2),
                    relationship=e.relationship,
                )
                for e in edges
            ],
        )

    # ---------------------------------------------------------------- groups

    def _special(self, kind: NodeKind) -> tuple[str, str] | None:
        if kind is NodeKind.MISSING:
            return "Unresolved", self.palette.missing
        if kind is NodeKind.TAG:
            return "Tags", self.palette.tag
        return None

    def _ranked(self, counts: Counter[str], fallback: str) -> Grouper:
        """The biggest groups get palette colours; the rest fall into `fallback`."""
        colour = {name: self.palette[i] for i, (name, _) in enumerate(counts.most_common(len(self.palette)))}

        def group(kind: NodeKind, key: str) -> tuple[str, str]:
            if special := self._special(kind):
                return special
            return (key, colour[key]) if key in colour else (fallback, self.palette.other)

        return group

    def _folder_namer(self) -> Callable[[str], str]:
        """Name the folder a path is grouped under: its first folder below the folders that every note shares.

        A vault kept entirely inside `repo/` would otherwise be one group in one colour; this groups it by
        `repo/docs`, `repo/tools` and so on. Notes sitting directly in the shared folder are grouped under it.
        """
        folders = [
            p.split("/")[:-1]
            for p in (n.path for n in self.graph.nodes.values() if n.kind in (NodeKind.NOTE, NodeKind.FILE))
            if p
        ]
        shared: list[str] = []
        if folders and all(folders):
            for parts in zip(*folders, strict=False):
                if len(set(parts)) > 1:
                    break
                shared.append(parts[0])
            if all(len(f) == len(shared) for f in folders):
                shared = shared[:-1]  # everything is in one folder: keep that folder as the group
        depth = len(shared)

        def name(path: str) -> str:
            parts = path.split("/")[:-1]
            if not parts:
                return ROOT_FOLDER
            return "/".join(parts[: depth + 1])

        return name

    def _folder_groups(self, folder_of: Callable[[str], str]) -> Grouper:
        return self._ranked(
            Counter(
                folder_of(n.path) if n.path else n.folder
                for n in self.graph.nodes.values()
                if n.kind in (NodeKind.NOTE, NodeKind.FILE, NodeKind.HEADING)
            ),
            "Other",
        )

    def _type_groups(self) -> Grouper:
        counts = Counter(n.type for n in self.graph.notes() if n.type)
        named = self._ranked(counts, "Other")
        return lambda kind, key: named(kind, key) if key or self._special(kind) else ("Untyped", self.palette.other)

    def _cluster_groups(self, ids: list[str], adjacency: dict[str, set[str]]) -> Grouper:
        nodes = self.graph.nodes
        cluster = CommunityDetector().detect([i for i in ids if nodes[i].kind is not NodeKind.TAG], adjacency)
        sizes = Counter(cluster.values())
        top = [c for c, size in sizes.most_common() if size > 1][: len(self.palette)]
        names = {}
        for c in top:
            members = [m for m in ids if cluster.get(m) == c]
            notes = [m for m in members if nodes[m].kind is NodeKind.NOTE] or members
            hub = max(notes, key=lambda m: (len(adjacency[m]), m))
            names[c] = f"Around “{nodes[hub].label[:40]}”"
        colour = {c: self.palette[i] for i, c in enumerate(top)}

        def group(kind: NodeKind, nid: str) -> tuple[str, str]:
            if special := self._special(kind):
                return special
            c = cluster.get(nid)
            return (names[c], colour[c]) if c in names else ("Unclustered", self.palette.other)

        return group

    def _legend(self, nodes: list[ViewNode], mode: int) -> list[LegendItem]:
        counts = Counter(n.group[mode] for n in nodes)
        colour = {n.group[mode]: n.color[mode] for n in nodes}
        order = sorted(counts, key=lambda g: (g in self.TAIL_GROUPS, -counts[g], g))
        return [LegendItem(name=g, color=colour[g], count=counts[g]) for g in order]

    # ---------------------------------------------------------------- sizes and links

    @staticmethod
    def _radius(kind: NodeKind, degree: int) -> float:
        base, grow = {NodeKind.NOTE: (4.5, 2.4), NodeKind.FILE: (3.5, 1.5), NodeKind.HEADING: (3.5, 1.5)}.get(
            kind, (3.5, 1.2)
        )
        return round(base + grow * math.sqrt(degree), 1)

    @staticmethod
    def _label_zoom(rank: int, total: int) -> float:
        """The 25 most linked nodes (or all, in a small graph) are labelled at every zoom level."""
        return 0 if total <= 60 or rank < 25 else round(0.9 + 3.0 * rank / total, 2)

    def _href(self, root: Path, path: str) -> str:
        target = root / path
        try:
            return quote(Path(os.path.relpath(target, self.out_dir)).as_posix())
        except ValueError:  # another drive on Windows
            return target.as_uri()
