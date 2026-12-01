"""One place that talks to Claude. Every AI command asks a question and gets a Pydantic object back."""

from __future__ import annotations

import copy
import os
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "claude-opus-5-5"
EFFORTS = ("low", "medium", "high", "xhigh", "max")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Schema keywords structured outputs may not accept; Pydantic still checks them after the answer arrives.
_DROP_KEYS = (
    "default",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "exclusiveMaximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "pattern",
    "format",
)


class AIError(RuntimeError):
    """The AI could not answer (missing SDK or key, refusal, cut-off answer)."""


class Usage(BaseModel):
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0

    def summary(self) -> str:
        return (
            f"{self.requests} AI requests, {self.input_tokens:,} input tokens "
            f"({self.cache_read_tokens:,} from cache), {self.output_tokens:,} output tokens"
        )


class AIClient:
    """AIClient().ask(prompt, Answer, system=...) -> Answer

    The key comes from the environment the way the Anthropic SDK reads it
    (ANTHROPIC_API_KEY).
    Refused requests are re-run on a fallback model chosen by the API.
    """

    def __init__(self, model: str | None = None, effort: str = "high", max_tokens: int = 16000) -> None:
        self.model = model or os.environ.get("CONSTELLATIONS_MODEL") or DEFAULT_MODEL
        self.effort = effort
        self.max_tokens = max_tokens
        self.usage = Usage()
        self._client: Any = None

    @property
    def effort(self) -> str:
        return self._effort

    @effort.setter
    def effort(self, value: str) -> None:
        if value not in EFFORTS:
            raise ValueError(f"effort must be one of {', '.join(EFFORTS)}")
        self._effort = value

    @property
    def max_tokens(self) -> int:
        return self._max_tokens

    @max_tokens.setter
    def max_tokens(self, value: int) -> None:
        if not 256 <= value <= 16000:
            raise ValueError("max_tokens must be between 256 and 16000 (larger answers need streaming)")
        self._max_tokens = value

    @property
    def client(self) -> Any:
        if self._client is None:
            try:
                import anthropic
            except ImportError as exc:
                raise AIError("the AI commands need the Anthropic SDK: pip install 'constellations[ai]'") from exc
            if int(anthropic.__version__.split(".")[0]) < 1:
                raise AIError(
                    f"the Anthropic SDK {anthropic.__version__} is too old for structured answers and "
                    "fallbacks: pip install -U 'anthropic>=1.0'"
                )
            self._client = anthropic.Anthropic()
        return self._client

    @staticmethod
    def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
        """JSON schema for structured outputs: every object closed and every field required."""
        schema = copy.deepcopy(model.model_json_schema())

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                for key in _DROP_KEYS:
                    if key in node and not isinstance(node[key], dict):
                        node.pop(key)
                if node.get("type") == "object" and "properties" in node:
                    node["additionalProperties"] = False
                    node["required"] = list(node["properties"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)

        walk(schema)
        return schema

    def ask(self, prompt: str, answer: type[T], system: str = "", context: str = "", effort: str | None = None) -> T:
        """Ask once and return the answer as `answer`.

        `system` is the fixed instruction; `context` is large shared text (the page catalogue)
        that is cached so later questions in the same run read it at a tenth of the price.
        """
        blocks: list[dict[str, Any]] = [
            {"type": "text", "text": system or "You maintain a personal knowledge base of Markdown notes."}
        ]
        if context:
            blocks.append({"type": "text", "text": context, "cache_control": {"type": "ephemeral"}})
        response = self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            system=blocks,
            output_config={
                "effort": effort or self.effort,
                "format": {"type": "json_schema", "schema": self.strict_schema(answer)},
            },
            messages=[{"role": "user", "content": prompt}],
        )
        self._count(response)
        if response.stop_reason == "refusal":
            raise AIError("the AI declined this request")
        if response.stop_reason == "max_tokens":
            raise AIError(f"the answer was cut off at {self.max_tokens} tokens; try a smaller input")
        text = next((b.text for b in response.content if b.type == "text"), "")
        return answer.model_validate_json(text)

    def _count(self, response: Any) -> None:
        usage = response.usage
        self.usage.requests += 1
        self.usage.input_tokens += (
            (usage.input_tokens or 0) + (usage.cache_read_input_tokens or 0) + (usage.cache_creation_input_tokens or 0)
        )
        self.usage.cache_read_tokens += usage.cache_read_input_tokens or 0
        self.usage.output_tokens += usage.output_tokens or 0
