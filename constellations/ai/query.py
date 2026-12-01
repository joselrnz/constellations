"""Answer a question from the wiki, citing its pages; optionally keep the answer as a synthesis page."""

from __future__ import annotations

from pydantic import BaseModel, Field

from constellations.ai.client import AIClient
from constellations.ai.pages import WIKI_RULES, PagePicker
from constellations.wiki import PageType, Wiki, WikiPage

SYSTEM = f"""You answer questions from a wiki, using only what its pages say.
{WIKI_RULES}
Cite pages inline as [[Page Title]] next to the claims they support. When the pages do not answer
the question, say so plainly and name what source would fill the gap."""


class Answer(BaseModel):
    answer: str = Field(description="Markdown answer with [[Page Title]] citations")
    title: str = Field(description="short title for this answer if it is saved as a page")
    summary: str = Field(description="one line saying what question the answer covers")
    cited: list[str] = Field(description="titles of the pages cited")


class Asker:
    """Asker(Wiki("my-wiki"), AIClient()).ask("What do the sources say about X?") -> Answer"""

    def __init__(self, wiki: Wiki, client: AIClient) -> None:
        self.wiki = wiki.require()
        self.client = client

    def ask(self, question: str) -> Answer:
        pages = self.wiki.pages()
        relevant = PagePicker(self.client, self.wiki).pick(pages, f"Question: {question}")
        return self.client.ask(
            f"Question: {question}\n\n--- Pages ---\n{PagePicker.as_text(relevant)}",
            Answer,
            system=SYSTEM,
            context=f"Page catalogue:\n{self.wiki.catalogue(pages)}",
        )

    def save(self, question: str, answer: Answer) -> str:
        page = WikiPage(
            title=answer.title,
            type=PageType.SYNTHESIS,
            summary=answer.summary,
            sources=answer.cited,
            body=f"**Question:** {question}\n\n{answer.answer}",
        )
        self.wiki.save(page)
        self.wiki.rebuild_index()
        self.wiki.log("query", answer.title, f"Question: {question}\nSaved: `{page.path}`")
        return page.path
