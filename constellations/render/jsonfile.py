from __future__ import annotations

from pydantic import BaseModel

from constellations.graph.models import EdgeKind, GraphStats, NodeKind
from constellations.render.base import Exporter
from constellations.view import ViewData


class JsonNode(BaseModel):
    id: str
    label: str
    kind: NodeKind
    type: str
    path: str
    folder: str
    tags: list[str]
    words: int
    x: float
    y: float


class JsonEdge(BaseModel):
    source: str
    target: str
    kind: EdgeKind
    confidence: float
    relationship: str


class JsonGraph(BaseModel):
    title: str
    stats: GraphStats
    nodes: list[JsonNode]
    edges: list[JsonEdge]


class JsonExporter(Exporter):
    """The graph as plain nodes and edges, for other tools."""

    suffix = ".json"

    def render(self, view: ViewData) -> str:
        nodes = [JsonNode.model_validate(n.model_dump()) for n in view.nodes]
        edges = [
            JsonEdge(
                source=view.nodes[e.source].id,
                target=view.nodes[e.target].id,
                kind=e.kind,
                confidence=e.confidence,
                relationship=e.relationship,
            )
            for e in view.edges
        ]
        return JsonGraph(title=view.title, stats=view.stats, nodes=nodes, edges=edges).model_dump_json(indent=1)
