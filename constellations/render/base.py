from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from constellations.view import ViewData


class Exporter(ABC):
    """Renders a ViewData to text; `write` saves it with LF line endings."""

    suffix: str = ""

    @abstractmethod
    def render(self, view: ViewData) -> str: ...

    def write(self, view: ViewData, path: str | Path) -> Path:
        path = Path(path).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.render(view), encoding="utf-8", newline="\n")
        return path
