"""A static SVG picture of the graph (light, for documents and printing)."""

from __future__ import annotations

from html import escape

from constellations.graph.models import EdgeKind, NodeKind
from constellations.render.base import Exporter
from constellations.view import ViewData, ViewNode

# Light theme: primary/tertiary text, strong border, surface.
INK, MUTED, EDGE, SURFACE = "#1e2124", "#6f747a", "#c5c9ce", "#ffffff"
AI_EDGE = "#FF6900"  # orange: links the AI found
FONT = "'Host Grotesk', ui-sans-serif, system-ui, -apple-system, 'Segoe UI', sans-serif"


class SvgExporter(Exporter):
    suffix = ".svg"

    def __init__(self, max_labels: int = 80, padding: int = 40) -> None:
        self.max_labels = max_labels
        self.padding = padding

    @property
    def max_labels(self) -> int:
        """Labels are tried on this many of the most linked nodes (all of them in graphs up to 120 nodes)."""
        return self._max_labels

    @max_labels.setter
    def max_labels(self, value: int) -> None:
        if value < 0:
            raise ValueError("max_labels must not be negative")
        self._max_labels = value

    def render(self, view: ViewData) -> str:
        nodes, pad, head = view.nodes, self.padding, 70
        if nodes:
            minx = min(n.x - n.r for n in nodes)
            maxx = max(n.x + n.r for n in nodes)
            miny = min(n.y - n.r for n in nodes)
            maxy = max(n.y + n.r for n in nodes)
        else:
            minx = miny = 0.0
            maxx = maxy = 100.0
        width = max(maxx - minx + 2 * pad + 160, 640)
        height = maxy - miny + 2 * pad + head
        ox, oy = pad - minx, pad + head - miny

        out = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
            f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="{FONT}">',
            f'<rect width="100%" height="100%" fill="{SURFACE}"/>',
            f'<text x="{pad}" y="38" font-size="18" font-weight="600" fill="{INK}">{escape(view.title)}</text>',
            f'<text x="{pad}" y="60" font-size="13" fill="{MUTED}">{escape(view.stats.summary())}</text>',
            f'<g stroke="{EDGE}" stroke-width="1">',
        ]
        for edge in view.edges:
            a, b = nodes[edge.source], nodes[edge.target]
            style = ""
            if edge.kind is EdgeKind.MENTION:
                style = ' stroke-dasharray="1 3" stroke-opacity="0.8"'
            elif edge.kind.is_ai:
                style = f' stroke="{AI_EDGE}" stroke-dasharray="5 3" stroke-opacity="{0.4 + 0.6 * edge.confidence:.2f}"'
            elif edge.kind in (EdgeKind.TAG, EdgeKind.HEADING) or b.kind is NodeKind.MISSING:
                style = ' stroke-dasharray="3 3"'
            out.append(
                f'<line x1="{a.x + ox:.1f}" y1="{a.y + oy:.1f}" x2="{b.x + ox:.1f}" y2="{b.y + oy:.1f}"{style}/>'
            )
        out.append("</g><g>")
        out.extend(self._node(n, ox, oy) for n in nodes)
        out.append(
            f'</g><g font-size="11" fill="{INK}" stroke="{SURFACE}" stroke-width="3" '
            'paint-order="stroke" stroke-linejoin="round">'
        )
        for i in self._labelled(nodes):
            n = nodes[i]
            label = n.label if len(n.label) <= 48 else n.label[:46] + "…"
            out.append(f'<text x="{n.x + ox + n.r + 3:.1f}" y="{n.y + oy + 4:.1f}">{escape(label)}</text>')
        out.append(f'</g><g font-size="12" fill="{INK}">')
        lx = width - 170
        for i, item in enumerate(view.legend.get("folder", [])[:12]):
            y = 32 + i * 20
            out.append(
                f'<circle cx="{lx + 5}" cy="{y - 4}" r="4.5" fill="{item.color}"/>'
                f'<text x="{lx + 16}" y="{y}">{escape(item.name[:18])}</text>'
                f'<text x="{width - pad + 20}" y="{y}" text-anchor="end" fill="{MUTED}">{item.count}</text>'
            )
        out.append("</g></svg>")
        return "\n".join(out)

    @staticmethod
    def _node(n: ViewNode, ox: float, oy: float) -> str:
        x, y, r, color = n.x + ox, n.y + oy, n.r, n.color[0]
        title = f"<title>{escape(n.label)}{' — ' + escape(n.path) if n.path else ''}</title>"
        if n.kind is NodeKind.MISSING:
            return (
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{SURFACE}" stroke="{color}" '
                f'stroke-width="1.5" stroke-dasharray="2 2">{title}</circle>'
            )
        if n.kind in (NodeKind.FILE, NodeKind.TAG):
            return (
                f'<rect x="{x - r:.1f}" y="{y - r:.1f}" width="{2 * r:.1f}" height="{2 * r:.1f}" rx="1.5" '
                f'fill="{color}" stroke="{SURFACE}">{title}</rect>'
            )
        return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}" stroke="{SURFACE}">{title}</circle>'

    def _labelled(self, nodes: list[ViewNode]) -> list[int]:
        """Most linked first; skip any label that would overlap one already placed."""
        order = sorted(
            range(len(nodes)),
            key=lambda i: (nodes[i].kind is NodeKind.MISSING, -nodes[i].degree, nodes[i].label.lower()),
        )
        if len(nodes) > 120:
            order = order[: self.max_labels]
        placed: list[tuple[float, float, float, float]] = []
        chosen = []
        for i in order:
            n = nodes[i]
            x0 = n.x + n.r + 3
            box = (x0, n.y - 7, x0 + min(len(n.label), 47) * 6.0 + 4, n.y + 7)
            if any(box[0] < b[2] and box[2] > b[0] and box[1] < b[3] and box[3] > b[1] for b in placed):
                continue
            placed.append(box)
            chosen.append(i)
        return sorted(chosen)
