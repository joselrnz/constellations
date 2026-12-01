"""Constellations: see Markdown notes as a graph, and keep an AI-maintained wiki of linked pages.

    from constellations import BuildOptions, GraphBuilder, ViewBuilder, HtmlExporter

    graph = GraphBuilder("notes", BuildOptions(tags=True)).build()
    view = ViewBuilder(graph, title="My notes").build()
    HtmlExporter().write(view, "notes-graph.html")

Packages:
    graph/    notes to graph: parser, link resolution, builder, models
    layout/   positions and clusters
    view/     what the page draws, colours, the written report
    render/   HTML, SVG and JSON exporters
    wiki/     the wiki folder: pages, index, log
    ai/       the parts that ask Claude (need `pip install "constellations[ai]"`)
    cli/      the `constellations` command
"""

from constellations.graph import (
    BuildOptions,
    Edge,
    EdgeKind,
    Graph,
    GraphBuilder,
    GraphStats,
    Heading,
    Link,
    LinkStyle,
    MarkdownParser,
    Node,
    NodeKind,
    Note,
    Vault,
)
from constellations.layout import CommunityDetector, ForceLayout, Point
from constellations.render import HtmlExporter, JsonExporter, SvgExporter
from constellations.view import GraphReport, Palette, ViewBuilder, ViewData
from constellations.wiki import PageType, Wiki, WikiPage

__version__ = "0.1.0"

__all__ = [
    "BuildOptions",
    "CommunityDetector",
    "Edge",
    "EdgeKind",
    "ForceLayout",
    "Graph",
    "GraphBuilder",
    "GraphReport",
    "GraphStats",
    "Heading",
    "HtmlExporter",
    "JsonExporter",
    "Link",
    "LinkStyle",
    "MarkdownParser",
    "Node",
    "NodeKind",
    "Note",
    "PageType",
    "Palette",
    "Point",
    "SvgExporter",
    "Vault",
    "ViewBuilder",
    "ViewData",
    "Wiki",
    "WikiPage",
]
