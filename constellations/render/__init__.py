"""Write a ViewData as HTML, SVG or JSON."""

from constellations.render.base import Exporter
from constellations.render.html import HtmlExporter
from constellations.render.jsonfile import JsonExporter
from constellations.render.svg import SvgExporter

EXPORTERS: dict[str, type[Exporter]] = {"html": HtmlExporter, "svg": SvgExporter, "json": JsonExporter}

__all__ = ["EXPORTERS", "Exporter", "HtmlExporter", "JsonExporter", "SvgExporter"]
