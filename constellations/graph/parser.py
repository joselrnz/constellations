"""Read one Markdown file into a Note: title, tags, headings, links, first paragraph."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from constellations.graph.models import Heading, Link, LinkStyle, Note


class MarkdownParser:
    """Turns Markdown text into a Note. Code blocks and HTML comments are ignored."""

    FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
    INLINE_CODE = re.compile(r"(`+).+?\1")
    HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
    HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
    WIKI_LINK = re.compile(r"(!?)\[\[([^\[\]\n]+?)\]\]")
    INLINE_LINK = re.compile(
        r"(!?)\[(?:[^\[\]\n]|\[[^\[\]\n]*\])*\]\(\s*"
        r"(<[^<>\n]+>|[^()\s]+(?:\([^()\s]*\)[^()\s]*)*)"
        r"(?:\s+(?:\"[^\"\n]*\"|'[^'\n]*'|\([^()\n]*\)))?\s*\)"
    )
    REFERENCE = re.compile(r"^\s{0,3}\[[^\]\n]+\]:\s*(<[^<>\n]+>|\S+)", re.M)
    TAG = re.compile(r"(?<![\w/&#\]\)])#([A-Za-z_][\w\-/]*)")
    HEX_COLOUR = re.compile(r"^[0-9a-fA-F]{3,8}$")
    FRONTMATTER = re.compile(r"---[ \t]*\r?\n(.*?)\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)", re.S)

    def __init__(self, excerpt_length: int = 280) -> None:
        self.excerpt_length = excerpt_length

    @property
    def excerpt_length(self) -> int:
        return self._excerpt_length

    @excerpt_length.setter
    def excerpt_length(self, value: int) -> None:
        if value < 20:
            raise ValueError("excerpt_length must be at least 20 characters")
        self._excerpt_length = value

    # ---------------------------------------------------------------- public

    def parse_file(self, file: Path, path: str) -> Note:
        """Parse a file on disk; `path` is its vault path (folder/name.md)."""
        return self.parse(file.read_text(encoding="utf-8", errors="replace"), path)

    def parse(self, text: str, path: str) -> Note:
        meta, body = self.split_frontmatter(text)
        lines = self.strip_code(body)
        headings = self._headings(lines)
        first_h1 = next((h.text for h in headings if h.level == 1), None)
        stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        content = "\n".join(lines)
        return Note(
            path=path,
            title=str(meta["title"]).strip() if meta.get("title") else (first_h1 or stem),
            type=str(meta.get("type") or "").strip().lower(),
            body=body.strip("\n"),
            aliases=Frontmatter.as_list(meta.get("aliases")) + Frontmatter.as_list(meta.get("alias")),
            tags=self._tags(meta, lines),
            headings=headings,
            links=self._links(content),
            excerpt=self._excerpt(lines),
            words=len(re.findall(r"\w+", content)),
        )

    @staticmethod
    def clean_inline(text: str) -> str:
        """Markdown inline syntax to plain text."""
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
        text = re.sub(r"!\[\[[^\]]*\]\]", "", text)
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
        text = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", text)
        text = re.sub(r"\[\[([^\]]*)\]\]", lambda m: m.group(1).split("#")[0] or m.group(1), text)
        text = re.sub(r"<[^>]+>", "", text)
        text = re.sub(r"(\*\*|__|\*|_|~~|==)(?=\S)(.+?)(?<=\S)\1", r"\2", text)
        return re.sub(r"\s+", " ", text).strip()

    # ---------------------------------------------------------------- pieces

    def split_frontmatter(self, text: str) -> tuple[dict[str, Any], str]:
        text = text.removeprefix("﻿")
        if not text.startswith("---"):
            return {}, text
        match = self.FRONTMATTER.match(text)
        if not match:
            return {}, text
        return Frontmatter.parse(match.group(1)), text[match.end() :]

    def strip_code(self, body: str) -> list[str]:
        """Blank out fenced code, inline code and HTML comments, keeping the line count."""
        body = self.HTML_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), body)
        lines: list[str] = []
        fence: str | None = None
        for line in body.splitlines():
            match = self.FENCE.match(line)
            if fence:
                if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                    fence = None
                lines.append("")
            elif match:
                fence = match.group(1)
                lines.append("")
            else:
                lines.append(self.INLINE_CODE.sub(" ", line))
        return lines

    def _headings(self, lines: list[str]) -> list[Heading]:
        found = []
        for line in lines:
            if match := self.HEADING.match(line):
                found.append(Heading(level=len(match.group(1)), text=self.clean_inline(match.group(2))))
        return found

    def _links(self, content: str) -> list[Link]:
        links = []
        for match in self.WIKI_LINK.finditer(content):
            target = re.split(r"[|#^]", match.group(2), maxsplit=1)[0].strip().rstrip("\\").strip()
            if target:
                links.append(Link(style=LinkStyle.WIKI, target=target, embed=bool(match.group(1))))
        for match in self.INLINE_LINK.finditer(content):
            if target := match.group(2).strip("<>").strip():
                links.append(Link(style=LinkStyle.PATH, target=target, embed=bool(match.group(1))))
        for match in self.REFERENCE.finditer(content):
            if target := match.group(1).strip("<>").strip():
                links.append(Link(style=LinkStyle.PATH, target=target))
        return links

    def _tags(self, meta: dict[str, Any], lines: list[str]) -> list[str]:
        listed = Frontmatter.as_list(meta.get("tags"), True) + Frontmatter.as_list(meta.get("tag"), True)
        tags = {t.lstrip("#").lower() for t in listed}
        for line in lines:
            if self.HEADING.match(line):
                continue
            for match in self.TAG.finditer(line):
                tag = match.group(1).rstrip("/-")
                if tag and not self.HEX_COLOUR.match(tag):
                    tags.add(tag.lower())
        tags.discard("")
        return sorted(tags)

    def _excerpt(self, lines: list[str]) -> str:
        paragraph: list[str] = []
        for line in lines:
            text = line.strip()
            if not text:
                if paragraph:
                    break
                continue
            if self.HEADING.match(text) or re.fullmatch(r"(#[\w\-/]+\s*)+", text) or re.fullmatch(r"[-*_=]{3,}", text):
                if paragraph:
                    break
                continue
            paragraph.append(re.sub(r"^(>\s*|[-*+]\s+|\d+[.)]\s+)", "", text))
            if sum(map(len, paragraph)) > 400:
                break
        excerpt = self.clean_inline(" ".join(paragraph))
        if len(excerpt) > self.excerpt_length:
            excerpt = excerpt[: self.excerpt_length - 3].rsplit(" ", 1)[0] + "…"
        return excerpt


class Frontmatter:
    """Reads the YAML block at the top of a note: pyyaml when installed, else a small parser
    that understands `key: value`, `key: [a, b]` and `- item` lists."""

    KEY = re.compile(r"([A-Za-z_][\w\-]*)\s*:\s*(.*)$")

    @classmethod
    def parse(cls, block: str) -> dict[str, Any]:
        try:
            import yaml
        except ImportError:
            return cls.parse_lite(block)
        try:
            data = yaml.safe_load(block)
        except yaml.YAMLError:
            return {}
        return data if isinstance(data, dict) else {}

    @classmethod
    def parse_lite(cls, block: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        key = None
        for line in block.splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            match = cls.KEY.match(line)
            if match and not line[0].isspace():
                key, value = match.group(1), match.group(2).strip()
                if value.startswith("[") and value.endswith("]"):
                    out[key] = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
                else:
                    out[key] = value.strip("'\"") if value else []
            elif key and line.lstrip().startswith("- "):
                if not isinstance(out.get(key), list):
                    out[key] = []
                out[key].append(line.lstrip()[2:].strip().strip("'\""))
        return out

    @staticmethod
    def as_list(value: Any, split_spaces: bool = False) -> list[str]:
        """A frontmatter value as a list of strings: lists stay lists, text is split on commas (and spaces)."""
        if value is None:
            return []
        if isinstance(value, (list, tuple, set)):
            return [str(v).strip() for v in value if v is not None and str(v).strip()]
        return [v.strip() for v in re.split(r"[,\s]+" if split_spaces else r",", str(value)) if v.strip()]
