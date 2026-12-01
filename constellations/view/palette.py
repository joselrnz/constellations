"""Group colours."""

from __future__ import annotations

import re
from collections.abc import Sequence

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

# Default group colours, strongest first.
LABEL_COLORS = ("#0693E3", "#FF6900", "#00D084", "#EB144C", "#9900EF", "#FCB900", "#F78DA7", "#7BDCB5", "#8ED1FC")


class Palette:
    """Colours for groups: the first len(colors) groups get their own, the rest share `other`."""

    def __init__(
        self,
        colors: Sequence[str] = LABEL_COLORS,
        other: str = "#ABB8C3",
        missing: str = "#9AA1A9",
        tag: str = "#8B9198",
    ) -> None:
        self.colors = colors
        self.other, self.missing, self.tag = other, missing, tag

    @property
    def colors(self) -> tuple[str, ...]:
        return self._colors

    @colors.setter
    def colors(self, value: Sequence[str]) -> None:
        bad = [c for c in value if not _HEX.match(c)]
        if bad or not value:
            raise ValueError(f"colours must be #rrggbb values, got {bad or 'none'}")
        self._colors = tuple(value)

    def __len__(self) -> int:
        return len(self._colors)

    def __getitem__(self, index: int) -> str:
        return self._colors[index] if 0 <= index < len(self._colors) else self.other
