"""Layout, the view model, the exporters and the report."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from constellations.graph import GraphBuilder
from constellations.layout import CommunityDetector, ForceLayout, Point
from constellations.render import HtmlExporter, JsonExporter, SvgExporter
from constellations.view import GraphReport, Palette, ViewBuilder, ViewData


@pytest.fixture
def view(vault: Path) -> ViewData:
    return ViewBuilder(GraphBuilder(vault, {"tags": True}).build(), "Sample").build()


class TestLayout:
    def test_same_input_same_picture(self) -> None:
        pairs = [(0, 1), (1, 2), (2, 0)]
        assert ForceLayout().run(4, pairs) == ForceLayout().run(4, pairs)

    def test_extend_keeps_old_positions(self) -> None:
        before = {0: Point(10, 10), 1: Point(80, 10)}
        after = ForceLayout().extend(before, 4, [(0, 1), (1, 2)])
        assert after[0] == before[0] and after[1] == before[1]
        assert after[2] != after[3]

    def test_settings_are_checked(self) -> None:
        with pytest.raises(ValueError):
            ForceLayout(spacing=0)
        with pytest.raises(ValueError):
            CommunityDetector(rounds=0)

    def test_clusters_without_networkx(self) -> None:
        adjacency = {"a": {"b"}, "b": {"a"}, "c": {"d"}, "d": {"c"}}
        clusters = CommunityDetector()._label_propagation(list(adjacency), adjacency)
        assert clusters["a"] == clusters["b"] != clusters["c"] == clusters["d"]


class TestView:
    def test_every_node_gets_a_position_colour_and_groups(self, view: ViewData) -> None:
        assert view.stats.notes == 7
        assert all(len(n.group) == 3 and len(n.color) == 3 for n in view.nodes)
        assert {"folder", "cluster"} <= set(view.legend)

    def test_palette_is_checked(self) -> None:
        with pytest.raises(ValueError):
            Palette(["blue"])
        assert Palette()[99] == Palette().other


class TestExporters:
    def test_html_is_one_offline_file(self, view: ViewData) -> None:
        page = HtmlExporter().render(view)
        assert "__DATA__" not in page and "__SCRIPT__" not in page and "__STYLES__" not in page
        assert "<script src" not in page and "http://" not in page.split('<script id="data"')[0]
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        assert json.loads(data)["title"] == "Sample"

    def test_fonts_are_inside_the_page(self, view: ViewData) -> None:
        page = HtmlExporter().render(view)
        assert "url(fonts/" not in page
        assert page.count("url(data:font/woff2;base64,") == 4  # two families, Latin and Latin Extended
        assert '<link rel="icon" href="data:image/svg+xml;base64,' in page

    def test_note_text_cannot_close_the_data_script(self, view: ViewData) -> None:
        view.nodes[0].body = "evil </script><script>alert(1)</script>"
        page = HtmlExporter().render(view)
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]
        assert "alert" in data  # still inside the JSON

    def test_page_template_is_checked(self) -> None:
        with pytest.raises(ValueError):
            HtmlExporter(page="<html></html>")

    def test_svg_is_valid_xml(self, view: ViewData) -> None:
        root = ET.fromstring(SvgExporter().render(view))
        assert root.tag.endswith("svg")

    def test_json_round_trip(self, view: ViewData, tmp_path: Path) -> None:
        path = JsonExporter().write(view, tmp_path / "g.json")
        data = json.loads(path.read_text(encoding="utf-8"))
        assert len(data["nodes"]) == len(view.nodes) and len(data["edges"]) == len(view.edges)


class TestReport:
    def test_sections(self, view: ViewData) -> None:
        report = GraphReport.from_view(view)
        text = report.to_markdown()
        assert report.hubs[0].title == "Study index"
        assert "## Most linked notes" in text and "## Mentioned without a link" in text


def test_folders_every_note_shares_are_skipped_for_colour(tmp_path: Path) -> None:
    """Notes all kept inside repo/ are grouped by repo/docs, repo/tools..., not as one repo group."""
    for rel in ("repo/README.md", "repo/docs/a.md", "repo/docs/b.md", "repo/tools/c.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("# " + Path(rel).stem + "\n[[a]]\n", encoding="utf-8")
    view = ViewBuilder(GraphBuilder(tmp_path).build(), "t").build()
    folders = {n.path: n.folder for n in view.nodes if n.path}
    assert folders == {
        "repo/README.md": "repo",
        "repo/docs/a.md": "repo/docs",
        "repo/docs/b.md": "repo/docs",
        "repo/tools/c.md": "repo/tools",
    }
    assert {item.name for item in view.legend["folder"]} >= {"repo", "repo/docs", "repo/tools"}


def test_one_shared_folder_stays_the_group(tmp_path: Path) -> None:
    for name in ("a", "b"):
        (tmp_path / "notes").mkdir(exist_ok=True)
        (tmp_path / "notes" / f"{name}.md").write_text(f"# {name}\n", encoding="utf-8")
    view = ViewBuilder(GraphBuilder(tmp_path).build(), "t").build()
    assert {n.folder for n in view.nodes if n.path} == {"notes"}
