"""A written report on the graph: hubs, orphans, missing pages, clusters, AI-found links."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date

from pydantic import BaseModel, Field

from constellations.graph.models import EdgeKind, GraphStats, NodeKind
from constellations.view.models import ViewData


class NoteRef(BaseModel):
    title: str
    path: str
    count: int = 0


class MissingPage(BaseModel):
    name: str
    referenced_by: list[str]


class Cluster(BaseModel):
    name: str
    size: int
    notes: list[str]


class UnlinkedMention(BaseModel):
    source: str
    target: str
    context: str


class AiLink(BaseModel):
    source: str
    target: str
    confidence: float
    relationship: str


class GraphReport(BaseModel):
    title: str
    created: date = Field(default_factory=date.today)
    stats: GraphStats
    hubs: list[NoteRef]  # most linked notes
    orphans: list[NoteRef]  # nothing links to them
    isolated: list[NoteRef]  # no links in or out
    missing: list[MissingPage]  # linked from 2+ notes but never written
    clusters: list[Cluster]
    mentions: list[UnlinkedMention]
    ai_links: list[AiLink]

    @classmethod
    def from_view(cls, view: ViewData, top: int = 10) -> GraphReport:
        nodes = view.nodes
        written = [e for e in view.edges if e.kind in (EdgeKind.LINK, EdgeKind.EMBED)]
        inbound, outbound = Counter(e.target for e in written), Counter(e.source for e in written)
        notes = [i for i, n in enumerate(nodes) if n.kind is NodeKind.NOTE]

        def ref(i: int, count: int = 0) -> NoteRef:
            return NoteRef(title=nodes[i].label, path=nodes[i].path, count=count)

        hubs = sorted(notes, key=lambda i: (-(inbound[i] + outbound[i]), nodes[i].label.lower()))
        referenced: dict[int, list[str]] = defaultdict(list)
        for e in written:
            if nodes[e.target].kind is NodeKind.MISSING:
                referenced[e.target].append(nodes[e.source].label)

        members: dict[str, list[int]] = defaultdict(list)
        for i in notes:
            members[nodes[i].group[1]].append(i)
        clusters = [
            Cluster(
                name=name,
                size=len(ids),
                notes=[nodes[i].label for i in sorted(ids, key=lambda i: -nodes[i].degree)[:5]],
            )
            for name, ids in members.items()
            if name != "Unclustered"
        ]

        ai = sorted((e for e in view.edges if e.kind.is_ai), key=lambda e: -e.confidence)
        mentions = [e for e in view.edges if e.kind is EdgeKind.MENTION]
        return cls(
            title=view.title,
            stats=view.stats,
            hubs=[ref(i, inbound[i] + outbound[i]) for i in hubs[:top] if inbound[i] + outbound[i]],
            orphans=[ref(i) for i in notes if not inbound[i] and outbound[i]],
            isolated=[ref(i) for i in notes if not inbound[i] and not outbound[i]],
            missing=sorted(
                (
                    MissingPage(name=nodes[i].label, referenced_by=sorted(set(by)))
                    for i, by in referenced.items()
                    if len(set(by)) >= 2
                ),
                key=lambda m: -len(m.referenced_by),
            ),
            clusters=sorted(clusters, key=lambda c: -c.size),
            mentions=[
                UnlinkedMention(source=nodes[e.source].label, target=nodes[e.target].label, context=e.relationship)
                for e in mentions
            ],
            ai_links=[
                AiLink(
                    source=nodes[e.source].label,
                    target=nodes[e.target].label,
                    confidence=e.confidence,
                    relationship=e.relationship,
                )
                for e in ai[: top * 3]
            ],
        )

    def to_markdown(self) -> str:
        lines = [f"# {self.title}: graph report", "", f"Made {self.created.isoformat()}. {self.stats.summary()}.", ""]

        def section(heading: str, rows: list[str], empty: str) -> None:
            lines.extend([f"## {heading}", ""] + (rows or [empty]) + [""])

        section(
            "Most linked notes",
            [f"{i}. {h.title} ({h.count} links) `{h.path}`" for i, h in enumerate(self.hubs, 1)],
            "No links yet.",
        )
        section(
            f"Pages people want ({len(self.missing)})",
            [
                f"- **{m.name}**, linked from {len(m.referenced_by)}: {', '.join(m.referenced_by[:6])}"
                for m in self.missing
            ],
            "Every name linked from two or more notes has a page.",
        )
        section(
            f"Nothing links to these ({len(self.orphans)})",
            [f"- {o.title} `{o.path}`" for o in self.orphans[:40]],
            "Every note is linked from somewhere.",
        )
        section(
            f"No links in or out ({len(self.isolated)})",
            [f"- {o.title} `{o.path}`" for o in self.isolated[:40]],
            "None.",
        )
        section(
            f"Clusters ({len(self.clusters)})",
            [f"- **{c.name}**: {c.size} note{'s' if c.size != 1 else ''}: {', '.join(c.notes)}" for c in self.clusters],
            "No clusters.",
        )
        if self.mentions:
            section(
                f"Mentioned without a link ({len(self.mentions)})",
                [f'- {m.source} names [[{m.target}]]: "{m.context}"' for m in self.mentions[:60]],
                "",
            )
        if self.ai_links:
            section(
                f"Links the AI found ({self.stats.ai_links})",
                [f"- {a.source} → {a.target} ({a.confidence:.2f}): {a.relationship}" for a in self.ai_links],
                "",
            )
        return "\n".join(lines).rstrip() + "\n"
