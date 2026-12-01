"""The wiki folder and the AI commands, with a fake client (no network, no cost)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from constellations.ai import AIClient, Asker, Ingester, LinkFinder, Linter
from constellations.ai.client import AIError
from constellations.ai.infer import FoundLink, FoundLinks
from constellations.ai.ingest import IngestPlan, PageDraft, SourceDraft, SourceReader
from constellations.ai.lint import ContentFindings, Contradiction
from constellations.ai.pages import PagePicks
from constellations.ai.query import Answer
from constellations.graph import EdgeKind, GraphBuilder
from constellations.wiki import PageType, Wiki, WikiPage

from .conftest import FakeClient


@pytest.fixture
def wiki(tmp_path: Path) -> Wiki:
    w = Wiki(tmp_path / "wiki")
    w.init()
    return w


class TestWiki:
    def test_init_creates_the_layout(self, wiki: Wiki) -> None:
        assert (wiki.pages_dir / "overview.md").is_file() and wiki.log_file.is_file() and wiki.index_file.is_file()
        assert (wiki.pages_dir / "concepts").is_dir() and wiki.raw_dir.is_dir()
        assert wiki.init() == []  # running it again creates nothing

    def test_page_round_trip(self, wiki: Wiki) -> None:
        wiki.save(
            WikiPage(title='Say "hi": a test', type=PageType.CONCEPT, summary="One line", tags=["x"], body="Body")
        )
        page = wiki.find('say "hi": a test')
        assert page and page.type is PageType.CONCEPT and page.summary == "One line" and page.tags == ["x"]
        assert page.path == "concepts/Say hi a test.md"

    def test_index_and_log(self, wiki: Wiki) -> None:
        wiki.save(WikiPage(title="Alpha", type=PageType.ENTITY, summary="First"))
        wiki.rebuild_index()
        wiki.log("ingest", "Alpha", "details")
        assert "- [[Alpha]]: First" in wiki.index_file.read_text(encoding="utf-8")
        assert wiki.logged_sources() == {"alpha"}

    def test_empty_titles_are_refused(self) -> None:
        with pytest.raises(ValueError):
            WikiPage(title="  ", type=PageType.CONCEPT)

    def test_health(self, wiki: Wiki) -> None:
        wiki.save(WikiPage(title="Source A", type=PageType.SOURCE, body="Talks about [[Nobody]] and [[Concept B]]."))
        wiki.save(WikiPage(title="Concept B", type=PageType.CONCEPT, body="x"))
        report = Linter(wiki).check()
        assert [b.name for b in report.broken] == ["Nobody"]
        assert report.empty == ["concepts/Concept B.md"]
        assert report.not_logged == ["Source A"]
        assert report.content is None


class TestClient:
    def test_schema_is_closed_and_complete(self) -> None:
        schema = AIClient.strict_schema(IngestPlan)
        page = schema["$defs"]["PageDraft"]
        assert page["additionalProperties"] is False and set(page["required"]) == set(page["properties"])

    def test_settings_are_checked(self) -> None:
        with pytest.raises(ValueError):
            AIClient(effort="extreme")
        with pytest.raises(ValueError):
            AIClient(max_tokens=10)


class TestLinkFinder:
    def test_asks_once_per_note_and_caches(self, vault: Path, tmp_path: Path) -> None:
        def answer(prompt: str) -> FoundLinks:
            if prompt.startswith("Note id: lonely note.md"):
                return FoundLinks(
                    links=[
                        FoundLink(target_id="index.md", relationship="belongs in the index", confidence=0.8),
                        FoundLink(target_id="nowhere.md", relationship="made up", confidence=0.9),
                    ]
                )
            return FoundLinks(links=[])

        graph = GraphBuilder(vault).build()
        client = FakeClient({"FoundLinks": answer})
        finder = LinkFinder(client, tmp_path / "cache.json")  # type: ignore[arg-type]
        assert finder.run(graph) == 1
        assert client.usage.requests == 7
        ai = [e for e in graph.edges if e.kind.is_ai]
        assert [(e.source, e.target, e.kind) for e in ai] == [("lonely note.md", "index.md", EdgeKind.INFERRED)]
        # a second run asks nothing: every note is cached
        again = LinkFinder(client, tmp_path / "cache.json")  # type: ignore[arg-type]
        assert again.pending(GraphBuilder(vault).build()) == []
        assert "nowhere.md" not in json.dumps(json.loads((tmp_path / "cache.json").read_text(encoding="utf-8")))


class TestIngestQueryLint:
    def test_ingest_writes_pages_index_and_log(self, wiki: Wiki, tmp_path: Path) -> None:
        source = tmp_path / "paper.md"
        source.write_text("# Attention paper\nTransformers use attention.", encoding="utf-8")
        plan = IngestPlan(
            source=SourceDraft(
                title="Attention paper",
                summary="The paper",
                tags=["ml"],
                body="## Summary\nIntroduces the [[Transformer]].",
            ),
            pages=[
                PageDraft(
                    title="Transformer",
                    type=PageType.CONCEPT,
                    summary="A model",
                    tags=[],
                    body="Built on [[Attention paper]].",
                )
            ],
            overview="Everything is about transformers now.",
            contradictions=["none really"],
        )
        result = Ingester(wiki, FakeClient({"PagePicks": PagePicks(paths=[]), "IngestPlan": plan})).ingest(source)  # type: ignore[arg-type]
        assert result.created == ["sources/Attention paper.md", "concepts/Transformer.md"]
        assert (wiki.raw_dir / "paper.md").is_file()  # the source was kept in raw/
        assert "[[Transformer]]" in wiki.index_file.read_text(encoding="utf-8")
        assert wiki.logged_sources() == {"attention paper"}
        assert "transformers now" in (wiki.pages_dir / "overview.md").read_text(encoding="utf-8")

    def test_query_and_save(self, wiki: Wiki) -> None:
        client = FakeClient(
            {
                "PagePicks": PagePicks(paths=["overview.md"]),
                "Answer": Answer(answer="It says [[Overview]].", title="What it says", summary="Q", cited=["Overview"]),
            }
        )
        asker = Asker(wiki, client)  # type: ignore[arg-type]
        answer = asker.ask("What does it say?")
        assert asker.save("What does it say?", answer) == "syntheses/What it says.md"
        assert "=== overview.md" in client.prompts[-1][1]  # the picked page was handed over

    def test_lint_with_ai(self, wiki: Wiki) -> None:
        findings = ContentFindings(
            contradictions=[Contradiction(pages=["A", "B"], description="disagree")], stale=[], gaps=[]
        )
        report = Linter(wiki, FakeClient({"ContentFindings": findings})).check()  # type: ignore[arg-type]
        assert report.problems == 1 and "disagree" in report.to_markdown()

    def test_unknown_file_types_need_markitdown(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(__import__("sys").modules, "markitdown", None)
        file = tmp_path / "deck.pptx"
        file.write_bytes(b"x")
        with pytest.raises(AIError):
            SourceReader().read(file)
