"""The page in a real browser: every control does something, dragging stays on screen, resizing keeps the fit.

Needs Playwright with Chromium (`pip install playwright && playwright install chromium`); skipped without it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from constellations.graph import GraphBuilder
from constellations.render import HtmlExporter
from constellations.view import ViewBuilder

sync_api = pytest.importorskip("playwright.sync_api")

HIDDEN = "document.querySelectorAll('.hidden').length"
FILLS = "[...document.querySelectorAll('#nodes > *')].map(e => e.getAttribute('fill')).join()"
VIEWBOX = "document.getElementById('graph').getAttribute('viewBox')"
POSITIONS = """[...document.querySelectorAll('#nodes > *')].map(e => [
  +(e.getAttribute('cx') ?? e.getAttribute('x')), +(e.getAttribute('cy') ?? e.getAttribute('y'))])"""


@pytest.fixture(scope="module")
def browser() -> Iterator[Any]:
    with sync_api.sync_playwright() as p:
        try:
            chromium = p.chromium.launch()
        except sync_api.Error as error:
            pytest.skip(f"Playwright has no Chromium: {error}")
        yield chromium
        chromium.close()


class Page:
    """One graph page open in the browser, with helpers to find and grab notes by title."""

    def __init__(self, browser: Any, folder: Path, out: Path) -> None:
        file = out / "graph.html"
        HtmlExporter().write(ViewBuilder(GraphBuilder(folder).build(), "Test notes").build(), file)
        self.page = browser.new_page(viewport={"width": 1280, "height": 860})
        self.errors: list[str] = []
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        self.page.goto(file.as_uri())
        self.page.wait_for_timeout(600)

    def js(self, script: str, arg: Any = None) -> Any:
        return self.page.evaluate(script, arg)

    def index(self, label: str) -> int:
        found: int = self.js(
            "label => JSON.parse(document.getElementById('data').textContent).nodes.findIndex(n => n.label === label)",
            label,
        )
        assert found >= 0, label
        return found

    def centre(self, label: str) -> tuple[float, float]:
        box = self.js(
            "i => { const r = document.querySelectorAll('#nodes > *')[i].getBoundingClientRect();"
            " return [r.x + r.width / 2, r.y + r.height / 2]; }",
            self.index(label),
        )
        return box[0], box[1]

    def drag(self, label: str, dx: float, dy: float) -> None:
        x, y = self.centre(label)
        mouse = self.page.mouse
        mouse.move(x, y)
        mouse.down()
        mouse.move(x + dx / 2, y + dy / 2, steps=6)
        mouse.move(x + dx, y + dy, steps=6)
        mouse.up()

    def click_note(self, label: str) -> None:
        self.page.mouse.click(*self.centre(label))
        self.page.wait_for_timeout(100)

    def toggle(self, kind: str) -> Any:
        return self.page.locator(f'#kindToggles button[data-kind="{kind}"]')

    def title(self) -> str:
        text: str = self.page.locator("#panelBody h2").inner_text()
        return text

    def changed(self, before: list[list[float]], after: list[list[float]], skip: int = -1) -> int:
        return sum(1 for i, (a, b) in enumerate(zip(before, after, strict=True)) if i != skip and a != b)


@pytest.fixture
def open_page(browser: Any, tmp_path: Path) -> Iterator[Callable[[Path], Page]]:
    pages: list[Page] = []

    def opener(folder: Path) -> Page:
        page = Page(browser, folder, tmp_path)
        pages.append(page)
        return page

    yield opener
    for page in pages:
        assert page.errors == [], page.errors
        page.page.close()


@pytest.fixture
def notes(vault: Path) -> Path:
    (vault / "orphan.md").write_text("# Orphan\nNothing points here.\n", encoding="utf-8")
    return vault


def test_every_show_hide_switch_hides_and_brings_back(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    kinds = page.js("[...document.querySelectorAll('#kindToggles button')].map(b => b.dataset.kind)")
    assert {"mention", "file", "missing", "alone", "motion"} <= set(kinds)
    for kind in kinds:
        if kind == "motion":
            continue
        button = page.toggle(kind)
        start = page.js(HIDDEN)
        button.click()
        assert button.get_attribute("aria-pressed") == "false", kind
        assert page.js(HIDDEN) > start, kind
        button.click()
        assert button.get_attribute("aria-pressed") == "true", kind
        assert page.js(HIDDEN) == start, kind


def test_colour_by_cluster_recolours(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    folder = page.js(FILLS)
    page.page.locator("#colorBy button", has_text="Cluster").click()
    assert page.js(FILLS) != folder
    page.page.locator("#colorBy button", has_text="Folder").click()
    assert page.js(FILLS) == folder


def test_dragging_pulls_neighbours_unless_motion_is_off(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    hub = page.index("Study index")
    before = page.js(POSITIONS)
    page.drag("Study index", 120, 60)
    page.page.wait_for_timeout(300)
    assert page.changed(before, page.js(POSITIONS), skip=hub) >= 3

    page.page.wait_for_timeout(2000)
    page.toggle("motion").click()
    assert page.toggle("motion").get_attribute("aria-pressed") == "false"
    before = page.js(POSITIONS)
    page.drag("Study index", -80, -40)
    page.page.wait_for_timeout(400)
    after = page.js(POSITIONS)
    assert after[hub] != before[hub]
    assert page.changed(before, after, skip=hub) == 0


def test_letting_go_of_a_busy_note_keeps_everything_on_screen(
    tmp_path: Path, open_page: Callable[[Path], Page]
) -> None:
    """A note with 120 links used to fly off to millions of units once let go."""
    folder = tmp_path / "hub"
    folder.mkdir()
    leaves = [f"Leaf {i}" for i in range(120)]
    (folder / "Hub.md").write_text("# Hub\n" + " ".join(f"[[{leaf}]]" for leaf in leaves), encoding="utf-8")
    for leaf in leaves:
        (folder / f"{leaf}.md").write_text(f"# {leaf}\nPart of [[Hub]].\n", encoding="utf-8")
    page = open_page(folder)
    start = page.js(POSITIONS)
    span = max(max(x for x, _ in start) - min(x for x, _ in start), max(y for _, y in start) - min(y for _, y in start))
    page.drag("Hub", 150, 90)
    page.page.wait_for_timeout(3000)
    for x, y in page.js(POSITIONS):
        assert math.isfinite(x) and math.isfinite(y)
        assert -span <= x <= 2 * span and -span <= y <= 2 * span
    page.click_note("Hub")
    assert page.title() == "Hub"


def test_zoom_buttons_and_fit(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    fitted = page.js(VIEWBOX)
    page.page.click("#zoomIn")
    zoomed = page.js(VIEWBOX)
    assert float(zoomed.split()[2]) < float(fitted.split()[2])
    page.page.click("#zoomOut")
    page.page.click("#zoomOut")
    assert float(page.js(VIEWBOX).split()[2]) > float(zoomed.split()[2])
    page.page.click("#zoomIn")
    page.page.click("#zoomIn")
    page.page.click("#fit")  # frames every note again (they may have settled a little since opening)
    x, y, w, h = map(float, page.js(VIEWBOX).split())
    assert w < float(zoomed.split()[2]) * 2
    for nx, ny in page.js(POSITIONS):
        assert x <= nx <= x + w and y <= ny <= y + h


def test_resizing_the_window_keeps_the_graph_fitted(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    fitted = page.js(VIEWBOX)
    for width, height in [(500, 900), (1400, 700), (800, 900), (1280, 860)]:
        page.page.set_viewport_size({"width": width, "height": height})
        page.page.wait_for_timeout(150)
    assert page.js(VIEWBOX) == fitted


def test_note_panel_tabs_path_and_back(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    page.click_note("Study index")
    assert page.title() == "Study index"
    page.page.click("[data-tab=links]")
    assert page.page.locator("[data-tab=links]").get_attribute("aria-selected") == "true"
    page.page.click("[data-tab=note]")
    assert page.page.locator("#panelBody .md").count() == 1

    page.page.click("[data-pathfrom]")
    page.click_note("Softmax")
    assert page.title() == "Study index → Softmax"
    assert page.page.locator("#panelBody .rows li").count() >= 3
    page.page.click("[data-clearpath]")
    page.page.click("[data-clear]")
    assert page.title() == "Test notes"


def test_folder_list_hides_a_folder(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    start = page.js(HIDDEN)
    page.page.locator("[data-group]").first.click()
    assert page.js(HIDDEN) > start
    page.page.locator("[data-group]").first.click()
    assert page.js(HIDDEN) == start


def search(page: Page, query: str) -> list[str]:
    """Type a query; return the result titles, best first."""
    page.page.fill("#q", query)
    found: list[str] = page.js(
        "[...document.querySelectorAll('#results li button')].map(b => b.firstChild.textContent)"
    )
    return found


def test_search_ranks_title_matches_above_text_matches(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    found = search(page, "softmax")
    assert found[0] == "Softmax"
    assert "Lonely" in found  # it only says "softmax" in its text
    assert search(page, "attention")[0] == "Attention"  # Study index also says "attention", in its text
    page.page.fill("#q", "softmax")
    page.page.press("#q", "Enter")
    assert page.title() == "Softmax"


def test_search_matches_word_starts_and_one_typo(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    assert search(page, "normal") == ["Softmax"]  # the start of "Normalises"
    assert page.page.locator("#results small strong").inner_text() == "Normalises"
    assert search(page, "normalizes") == ["Softmax"]  # one letter off
    assert search(page, "softmxa")[0] == "Softmax"  # two letters swapped count as one typo
    assert search(page, "zoftmxx") == []  # two letters off is too far


def test_search_needs_every_word(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    assert search(page, "weights values") == ["Attention"]
    assert search(page, "weights zebra") == []
    assert page.page.locator("#results li.empty").inner_text() == "No matches"


def test_search_skips_hidden_notes(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    assert search(page, "orphan") == ["Orphan"]
    page.toggle("alone").click()
    assert search(page, "orphan") == []


def test_unconnected_switch_hides_lone_notes_and_refits(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    orphan = page.index("Orphan")
    fitted = page.js(VIEWBOX)
    page.toggle("alone").click()
    assert page.js(f"document.querySelectorAll('#nodes > *')[{orphan}].classList.contains('hidden')")
    assert page.js(VIEWBOX) != fitted
    page.toggle("alone").click()
    assert not page.js(f"document.querySelectorAll('#nodes > *')[{orphan}].classList.contains('hidden')")


def test_links_inside_a_folder_take_its_colour(notes: Path, open_page: Callable[[Path], Page]) -> None:
    page = open_page(notes)
    tinted = page.js("[...document.querySelectorAll('.edge.tinted')].map(e => e.style.getPropertyValue('--c'))")
    assert tinted, "links between notes of the same folder are coloured"
    assert page.js("document.querySelectorAll('.edge.mention.tinted, .edge.soft.tinted').length") == 0

    page.click_note("Attention")  # in ml/, links to math/Softmax and ml/Embeddings
    colours = page.js("[...document.querySelectorAll('#edges .hl')].map(e => getComputedStyle(e).stroke)")
    assert len(set(colours)) >= 2, "a selected note's links show the colours of the notes they lead to"
