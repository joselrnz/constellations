"""Shared fixtures: a small notes folder that uses every link form, and a fake AI client."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from constellations.ai.client import Usage

NOTES = {
    "index.md": """---
title: Study index
tags: [index, school]
---
# Index
Start here. See [[Transformers]], [[Attention|the attention note]] and [linear algebra](math/linear-algebra.md).
Also [[Missing Note]] and ![[diagram.png]] and [paper](assets/paper.pdf).
```
[[not a link]] #notatag
```
#overview
""",
    "ml/Transformers.md": (
        "# Transformers\nBuilt from [[Attention#Scaled dot product]] blocks and [[Embeddings]]. #ml\n"
        "## Encoder\n## Decoder\n"
    ),
    "ml/Attention.md": (
        "---\naliases: [self-attention]\n---\n"
        "# Attention\nWeights values. Uses [[math/Softmax]] and [[linear-algebra]].\n"
    ),
    "ml/Embeddings.md": (
        "# Embeddings\nVectors. See [[self-attention]] and [ref][1].\n\n[1]: ../math/linear-algebra.md\n"
    ),
    "math/Softmax.md": "# Softmax\nNormalises scores. [[Ghost]]\n",
    "math/linear-algebra.md": "# Linear algebra\nMatrices. Back to [index](../index.md).\n",
    "lonely note.md": "# Lonely\nI still want to read about Transformers and how softmax fits in.\n",
    "assets/diagram.png": "png",
    "assets/paper.pdf": "pdf",
}


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    root = tmp_path / "notes"
    for rel, text in NOTES.items():
        file = root / rel
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    return root


class FakeClient:
    """Stands in for AIClient: answers come from a dict keyed by the answer model's name."""

    def __init__(self, answers: dict[str, BaseModel | Callable[[str], BaseModel]]) -> None:
        self.answers = answers
        self.prompts: list[tuple[str, str]] = []
        self.usage = Usage()

    def ask(self, prompt: str, answer: type[BaseModel], **_: Any) -> BaseModel:
        self.prompts.append((answer.__name__, prompt))
        self.usage.requests += 1
        reply = self.answers[answer.__name__]
        return reply(prompt) if callable(reply) else reply
