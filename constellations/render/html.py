"""The interactive page: one self-contained HTML file, nothing loaded from the internet.

The page is edited as three files in render/page/ (page.html, styles.css, app.js) and put
together here, so the written file still works offline and on its own.
"""

from __future__ import annotations

import base64
import re
from html import escape
from importlib.resources import files

from constellations.render.base import Exporter
from constellations.view import ViewData

PAGE = files("constellations.render") / "page"
FONT_URL = re.compile(r"url\((fonts/[\w.-]+\.woff2)\)")


def embed_fonts(styles: str) -> str:
    """Swap each url(fonts/x.woff2) for the font itself, so the page needs no other file."""

    def data(match: re.Match[str]) -> str:
        font = PAGE.joinpath(*match.group(1).split("/"))
        if not font.is_file():
            return match.group(0)
        return f"url(data:font/woff2;base64,{base64.b64encode(font.read_bytes()).decode('ascii')})"

    return FONT_URL.sub(data, styles)


def icon_uri() -> str:
    """The tab icon (page/icon.svg) as a data URI."""
    svg = (PAGE / "icon.svg").read_bytes()
    return f"data:image/svg+xml;base64,{base64.b64encode(svg).decode('ascii')}"


class HtmlExporter(Exporter):
    suffix = ".html"
    PLACEHOLDERS = ("__TITLE__", "__STYLES__", "__SCRIPT__", "__DATA__")

    def __init__(self, page: str | None = None, styles: str | None = None, script: str | None = None) -> None:
        self.page = page or (PAGE / "page.html").read_text(encoding="utf-8")
        self.styles = embed_fonts(styles if styles is not None else (PAGE / "styles.css").read_text(encoding="utf-8"))
        self.script = script if script is not None else (PAGE / "app.js").read_text(encoding="utf-8")

    @property
    def page(self) -> str:
        """Page source with __TITLE__, __STYLES__, __SCRIPT__ and __DATA__ placeholders."""
        return self._page

    @page.setter
    def page(self, value: str) -> None:
        missing = [p for p in self.PLACEHOLDERS if p not in value]
        if missing:
            raise ValueError(f"page is missing {', '.join(missing)}")
        self._page = value

    def render(self, view: ViewData) -> str:
        data = view.model_dump_json().replace("</", "<\\/")  # keep </script> inside the JSON harmless
        # The data goes in last, so text inside notes can never be mistaken for a placeholder.
        return (
            self.page.replace("__STYLES__", self.styles)
            .replace("__SCRIPT__", self.script)
            .replace("__TITLE__", escape(view.title))
            .replace("__ICON__", icon_uri())
            .replace("__DATA__", data)
        )
