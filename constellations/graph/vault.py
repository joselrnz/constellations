"""The folder of notes: which files exist and what each link points to."""

from __future__ import annotations

import os
import posixpath
import re
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple
from urllib.parse import unquote

from constellations.graph.models import Link, LinkStyle

NOTE_EXTENSIONS = frozenset({".md", ".markdown", ".mdx", ".qmd"})
SKIP_DIRS = frozenset({"node_modules", "__pycache__", "venv", "site-packages", "dist", "build"})
FOLDER_NOTES = ("README.md", "readme.md", "index.md", "_index.md")
_SCHEME = re.compile(r"^[A-Za-z][\w+.\-]*:")


class Resolution(NamedTuple):
    """Where a link points. `target` is a vault path; `missing` means it should show as unresolved."""

    target: str | None
    missing: bool = False


class Vault:
    """Indexes every file under a folder and resolves links the way Obsidian does."""

    def __init__(self, root: str | Path, include_hidden: bool = False) -> None:
        root = Path(root).expanduser()
        if not root.is_dir():
            raise NotADirectoryError(f"not a folder: {root}")
        self._root = root.resolve()
        self._files = self._scan(include_hidden)
        self._by_path = {f.lower(): f for f in self._files}
        self._by_stem: dict[str, list[str]] = defaultdict(list)
        self._by_name: dict[str, list[str]] = defaultdict(list)
        self._dirs: set[str] = set()
        for f in self._files:
            self._by_name[posixpath.basename(f).lower()].append(f)
            if self.is_note(f):
                self._by_stem[posixpath.splitext(posixpath.basename(f))[0].lower()].append(f)
            parts = f.lower().split("/")[:-1]
            self._dirs.update("/".join(parts[: i + 1]) for i in range(len(parts)))

    @staticmethod
    def is_note(path: str) -> bool:
        return posixpath.splitext(path)[1].lower() in NOTE_EXTENSIONS

    @property
    def root(self) -> Path:
        return self._root

    @property
    def files(self) -> list[str]:
        return list(self._files)

    @property
    def notes(self) -> list[str]:
        return [f for f in self._files if self.is_note(f)]

    def path_of(self, rel: str) -> Path:
        return self._root / rel

    def add_aliases(self, path: str, aliases: list[str]) -> None:
        """Let [[alias]] links find the note at `path`."""
        for alias in aliases:
            bucket = self._by_stem[alias.lower()]
            if path not in bucket:
                bucket.append(path)

    def resolve(self, link: Link, source: str) -> Resolution:
        if link.style is LinkStyle.WIKI:
            return Resolution(self._resolve_name(link.target, source), missing=True)
        return self._resolve_path(link.target, source)

    # ---------------------------------------------------------------- internals

    def _scan(self, include_hidden: bool) -> list[str]:
        files: list[str] = []
        for dirpath, dirnames, filenames in os.walk(self._root):
            dirnames[:] = sorted(
                d for d in dirnames if d not in SKIP_DIRS and (include_hidden or not d.startswith("."))
            )
            rel_dir = Path(dirpath).relative_to(self._root).as_posix()
            files.extend(
                name if rel_dir == "." else f"{rel_dir}/{name}"
                for name in sorted(filenames)
                if include_hidden or not name.startswith(".")
            )
        return files

    def _closest(self, candidates: list[str], source: str) -> str:
        """Prefer the same folder as the linking note, then the shortest path."""
        here = posixpath.dirname(source)
        return min(candidates, key=lambda c: (posixpath.dirname(c) != here, c.count("/"), len(c), c))

    def _resolve_name(self, target: str, source: str) -> str | None:
        wanted = target.replace("\\", "/").strip().lstrip("/").lower()
        for candidate in (wanted, *(wanted + ext for ext in (".md", ".markdown", ".mdx", ".qmd"))):
            if candidate in self._by_path:
                return self._by_path[candidate]
        name = wanted.rsplit("/", 1)[-1]
        stem = next((name[: -len(ext)] for ext in NOTE_EXTENSIONS if name.endswith(ext)), name)
        candidates = list(self._by_stem.get(stem, [])) or list(self._by_name.get(name, []))
        if "/" in wanted:  # [[folder/Note]]: keep candidates whose path ends that way
            suffix = posixpath.splitext(wanted)[0]
            candidates = [c for c in candidates if posixpath.splitext(c.lower())[0].endswith(suffix)] or candidates
        return self._closest(candidates, source) if candidates else None

    def _resolve_path(self, target: str, source: str) -> Resolution:
        if _SCHEME.match(target) or target.startswith(("#", "//")):
            return Resolution(None)  # web link, mailto:, in-page anchor
        dest = unquote(target.split("#", 1)[0].split("?", 1)[0])
        if not dest:
            return Resolution(None)
        base = "" if dest.startswith("/") else posixpath.dirname(source)
        path = posixpath.normpath(posixpath.join(base, dest.lstrip("/")))
        if path == ".." or path.startswith("../"):
            return Resolution(None)  # outside the vault
        for candidate in (path, path + ".md"):
            if candidate.lower() in self._by_path:
                return Resolution(self._by_path[candidate.lower()])
        if dest.endswith("/") or path == "." or path.lower() in self._dirs:
            for name in FOLDER_NOTES:  # a folder link points at its README/index note
                candidate = name if path == "." else f"{path}/{name}"
                if candidate.lower() in self._by_path:
                    return Resolution(self._by_path[candidate.lower()])
            return Resolution(None)
        ext = posixpath.splitext(path)[1].lower()
        return Resolution(self._resolve_name(dest, source), missing=ext in NOTE_EXTENSIONS or ext == "")
