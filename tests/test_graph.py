"""Reading notes: parser, link resolution, graph building, mentions and edge rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from constellations.graph import (
    BuildOptions,
    EdgeKind,
    Graph,
    GraphBuilder,
    LinkStyle,
    MarkdownParser,
    MentionFinder,
    Node,
    NodeKind,
    Vault,
)
from constellations.graph.models import Link


def edge_set(graph: Graph) -> set[tuple[str, str, str]]:
    return {(e.source, e.target, e.kind.value) for e in graph.edges}


# ---------------------------------------------------------------- parser


class TestParser:
    def test_frontmatter_title_tags_and_code_blocks(self) -> None:
        note = MarkdownParser().parse(
            "---\ntitle: Hello\ntags: [a, b]\naliases: [hi]\n---\n# Other\n```\n[[x]] #nope\n```\nText #c and #fff\n",
            "folder/hello.md",
        )
        assert note.title == "Hello"
        assert note.aliases == ["hi"]
        assert note.tags == ["a", "b", "c"]  # #fff is a colour, code is skipped
        assert note.links == []
        assert note.folder == "folder"

    def test_every_link_form(self) -> None:
        note = MarkdownParser().parse(
            "[[A]] [[B|alias]] [[C#Heading]] ![[d.png]] [e](e.md) ![f](f.png) [g][1]\n\n[1]: <g note.md>\n", "x.md"
        )
        assert [(link.style, link.target, link.embed) for link in note.links] == [
            (LinkStyle.WIKI, "A", False),
            (LinkStyle.WIKI, "B", False),
            (LinkStyle.WIKI, "C", False),
            (LinkStyle.WIKI, "d.png", True),
            (LinkStyle.PATH, "e.md", False),
            (LinkStyle.PATH, "f.png", True),
            (LinkStyle.PATH, "g note.md", False),
        ]

    def test_title_falls_back_to_h1_then_file_name(self) -> None:
        assert MarkdownParser().parse("# From heading\n", "a/b.md").title == "From heading"
        assert MarkdownParser().parse("no heading", "a/plain name.md").title == "plain name"

    def test_excerpt_is_the_first_paragraph_as_plain_text(self) -> None:
        note = MarkdownParser().parse("# T\n\nSome **bold** and [[Link|shown]] text.\n\nSecond.\n", "t.md")
        assert note.excerpt == "Some bold and shown text."

    def test_excerpt_length_is_checked(self) -> None:
        with pytest.raises(ValueError):
            MarkdownParser(excerpt_length=5)


# ---------------------------------------------------------------- vault


class TestVault:
    def test_wikilinks_resolve_by_name_alias_and_path(self, vault: Path) -> None:
        v = Vault(vault)
        v.add_aliases("ml/Attention.md", ["self-attention"])
        resolve = lambda target: v.resolve(Link(style=LinkStyle.WIKI, target=target), "index.md").target
        assert resolve("Transformers") == "ml/Transformers.md"
        assert resolve("self-attention") == "ml/Attention.md"
        assert resolve("math/Softmax") == "math/Softmax.md"
        assert resolve("diagram.png") == "assets/diagram.png"
        assert resolve("Nowhere") is None

    def test_path_links(self, vault: Path) -> None:
        v = Vault(vault)
        path = lambda target, src="ml/Embeddings.md": v.resolve(Link(style=LinkStyle.PATH, target=target), src)
        assert path("../math/linear-algebra.md").target == "math/linear-algebra.md"
        assert path("https://example.com").target is None
        assert path("../../outside.md").target is None
        missing = path("gone.md")
        assert missing.target is None and missing.missing

    def test_not_a_folder(self, tmp_path: Path) -> None:
        with pytest.raises(NotADirectoryError):
            Vault(tmp_path / "nope")


# ---------------------------------------------------------------- builder


class TestBuilder:
    def test_sample_graph(self, vault: Path) -> None:
        graph = GraphBuilder(vault).build()
        stats = graph.stats
        assert (stats.notes, stats.files, stats.missing, stats.links) == (7, 2, 2, 14)
        edges = edge_set(graph)
        assert ("index.md", "assets/diagram.png", "embed") in edges
        assert ("ml/Embeddings.md", "math/linear-algebra.md", "link") in edges  # reference-style link
        assert ("ml/Embeddings.md", "ml/Attention.md", "link") in edges  # alias
        assert ("index.md", "missing:missing note", "link") in edges

    def test_options(self, vault: Path) -> None:
        graph = GraphBuilder(vault, {"tags": True, "headings": True, "unresolved": False, "mentions": False}).build()
        kinds = {n.kind for n in graph.nodes.values()}
        assert NodeKind.TAG in kinds and NodeKind.HEADING in kinds and NodeKind.MISSING not in kinds
        assert graph.stats.mentions == 0

    def test_excluded_notes_are_left_out(self, vault: Path) -> None:
        graph = GraphBuilder(vault, BuildOptions(exclude=("index.md",))).build()
        assert "index.md" not in graph.nodes
        assert ("math/linear-algebra.md", "index.md", "link") not in edge_set(graph)

    def test_options_are_validated(self, vault: Path) -> None:
        with pytest.raises(ValueError):
            GraphBuilder(vault, {"tags": "maybe"})


# ---------------------------------------------------------------- mentions


class TestMentions:
    def test_unlinked_mentions(self, vault: Path) -> None:
        graph = GraphBuilder(vault).build()
        mentions = {(e.source, e.target) for e in graph.edges if e.kind is EdgeKind.MENTION}
        assert ("lonely note.md", "ml/Transformers.md") in mentions
        # one-word titles only match as written: "softmax" in lower case is not the note "Softmax"
        assert ("lonely note.md", "math/Softmax.md") not in mentions

    def test_linked_and_generic_names_are_skipped(self, vault: Path) -> None:
        graph = GraphBuilder(vault, {"mentions": False}).build()
        notes = MarkdownParser()
        parsed = [notes.parse_file(vault / p, p) for p in ("index.md", "ml/Transformers.md", "math/Softmax.md")]
        found = MentionFinder().find(graph, parsed)
        assert all(not graph.has_link(m.source, m.target) for m in found)
        assert "index" in MentionFinder.GENERIC

    def test_settings_are_checked(self) -> None:
        with pytest.raises(ValueError):
            MentionFinder(min_length=1)


# ---------------------------------------------------------------- edge rules


class TestEdges:
    @pytest.fixture
    def graph(self) -> Graph:
        g = Graph()
        for nid in "abc":
            g.add_node(Node(id=nid, label=nid.upper(), kind=NodeKind.NOTE))
        return g

    def test_written_link_beats_everything(self, graph: Graph) -> None:
        graph.add_edge("a", "b", EdgeKind.LINK)
        graph.add_edge("a", "b", EdgeKind.EMBED)
        graph.add_edge("b", "a", EdgeKind.INFERRED, 0.9, "x")
        graph.add_edge("a", "b", EdgeKind.MENTION)
        assert edge_set(graph) == {("a", "b", "link")}

    def test_one_ai_link_per_pair_keeps_the_surest(self, graph: Graph) -> None:
        graph.add_edge("a", "c", EdgeKind.AMBIGUOUS, 0.5)
        graph.add_edge("c", "a", EdgeKind.INFERRED, 0.9)
        assert edge_set(graph) == {("c", "a", "inferred")}
        assert graph.stats.ai_links == 1

    def test_mentions_stay_out_of_adjacency_by_default(self, graph: Graph) -> None:
        graph.add_edge("a", "b", EdgeKind.MENTION)
        assert graph.adjacency()["a"] == set()
        assert graph.adjacency(include_mentions=True)["a"] == {"b"}

    def test_self_links_are_ignored(self, graph: Graph) -> None:
        graph.add_edge("a", "a", EdgeKind.LINK)
        assert graph.edges == []
