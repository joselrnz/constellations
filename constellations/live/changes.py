"""Remember the last build and say what the next one added or removed."""

from __future__ import annotations

from datetime import datetime

from constellations.graph.models import NodeKind
from constellations.layout import Point
from constellations.view.models import Changes, ViewData


class ChangeTracker:
    """tracker.compare(view) -> Changes since the previous view (None for the first one)."""

    def __init__(self) -> None:
        self._nodes: set[str] = set()
        self._edges: set[tuple[str, str, str]] = set()
        self._titles: dict[str, str] = {}
        self._positions: dict[str, Point] = {}
        self._built: datetime | None = None

    @property
    def positions(self) -> dict[str, Point]:
        """Node id -> where it was drawn last time, so the next build keeps it there."""
        return dict(self._positions)

    def compare(self, view: ViewData) -> Changes | None:
        ids = [n.id for n in view.nodes]
        edge_keys = [(ids[e.source], ids[e.target], e.kind.value) for e in view.edges]
        changes = None
        if self._built is not None:
            changes = Changes(
                since=self._built.strftime("%H:%M"),
                new_nodes=[i for i, n in enumerate(view.nodes) if n.id not in self._nodes and n.kind is NodeKind.NOTE],
                new_edges=[k for k, key in enumerate(edge_keys) if key not in self._edges],
                removed=sorted(self._titles[n] for n in self._nodes - set(ids) if n in self._titles),
            )
        self._nodes = set(ids)
        self._edges = set(edge_keys)
        self._titles = {n.id: n.label for n in view.nodes if n.kind is NodeKind.NOTE}
        self._positions = {n.id: Point(n.x, n.y) for n in view.nodes}
        self._built = datetime.now()
        return changes
