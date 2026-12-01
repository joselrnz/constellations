"""What the page draws: the graph as positioned, coloured nodes and edges."""

from __future__ import annotations

from pydantic import BaseModel, Field

from constellations.graph.models import EdgeKind, GraphStats, NodeKind

COLOR_MODES = ("folder", "cluster", "type")


class ViewNode(BaseModel):
    id: str
    label: str
    kind: NodeKind
    path: str
    folder: str
    type: str
    tags: list[str]
    excerpt: str
    words: int
    body: str
    degree: int
    x: float
    y: float
    r: float
    group: tuple[str, str, str]  # (folder, cluster, type) group
    color: tuple[str, str, str]  # colour in each colour mode
    label_zoom: float  # zoom level from which the label is shown (0 = always)
    href: str = ""  # link to the file, relative to the HTML page


class ViewEdge(BaseModel):
    source: int
    target: int
    kind: EdgeKind
    confidence: float = 1.0
    relationship: str = ""


class LegendItem(BaseModel):
    name: str
    color: str
    count: int


class Changes(BaseModel):
    """What a rebuild added or removed, so the page can point it out."""

    since: str  # time of the previous build, e.g. "21:40"
    new_nodes: list[int] = Field(default_factory=list)  # indexes into ViewData.nodes
    new_edges: list[int] = Field(default_factory=list)  # indexes into ViewData.edges
    removed: list[str] = Field(default_factory=list)  # titles of notes that are gone

    @property
    def empty(self) -> bool:
        return not (self.new_nodes or self.new_edges or self.removed)


class ViewData(BaseModel):
    title: str
    stats: GraphStats
    nodes: list[ViewNode]
    edges: list[ViewEdge]
    legend: dict[str, list[LegendItem]] = Field(default_factory=dict)
    live: bool = False  # written by `constellations watch`: the page reloads itself
    changes: Changes | None = None  # what the last rebuild changed (watch only)
