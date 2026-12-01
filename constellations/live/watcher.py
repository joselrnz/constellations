"""Notice when notes change, by comparing file times and sizes (no extra packages, works everywhere)."""

from __future__ import annotations

import os
import time
from pathlib import Path

from constellations.graph.vault import NOTE_EXTENSIONS, SKIP_DIRS


class FolderWatcher:
    """FolderWatcher("notes").wait() blocks until a note is added, changed or removed."""

    def __init__(self, root: str | Path, interval: float = 1.0, include_hidden: bool = False) -> None:
        self.root = Path(root).expanduser().resolve()
        self.interval = interval
        self.include_hidden = include_hidden
        self._last = self.snapshot()

    @property
    def interval(self) -> float:
        """Seconds between checks."""
        return self._interval

    @interval.setter
    def interval(self, value: float) -> None:
        if value < 0.2:
            raise ValueError("interval must be at least 0.2 seconds")
        self._interval = value

    def snapshot(self) -> dict[str, tuple[float, int]]:
        """Note path -> (modified time, size). Only note files count, so writing the page never triggers a rebuild."""
        found = {}
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and (self.include_hidden or not d.startswith("."))]
            for name in filenames:
                if os.path.splitext(name)[1].lower() not in NOTE_EXTENSIONS:
                    continue
                path = os.path.join(dirpath, name)
                try:
                    stat = os.stat(path)
                except OSError:
                    continue
                found[path] = (stat.st_mtime, stat.st_size)
        return found

    def changed(self) -> list[str]:
        """Paths added, changed or removed since the last call (relative to the root)."""
        now = self.snapshot()
        paths = {p for p in now.keys() | self._last.keys() if now.get(p) != self._last.get(p)}
        self._last = now
        return sorted(Path(p).relative_to(self.root).as_posix() for p in paths)

    def wait(self) -> list[str]:
        """Block until something changes; a short pause after lets an editor finish saving."""
        while True:
            time.sleep(self.interval)
            if changed := self.changed():
                time.sleep(0.3)
                return sorted(set(changed) | set(self.changed()))
