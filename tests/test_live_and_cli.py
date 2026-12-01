"""watch's parts (folder watcher, change tracker, local server) and the command line end to end."""

from __future__ import annotations

import time
import urllib.request
from pathlib import Path

import pytest

from constellations.cli import App
from constellations.graph import GraphBuilder
from constellations.live import ChangeTracker, FolderWatcher, LiveServer
from constellations.view import ViewBuilder


class TestLive:
    def test_watcher_sees_new_changed_and_removed_notes(self, vault: Path) -> None:
        watcher = FolderWatcher(vault, interval=0.2)
        (vault / "new.md").write_text("# New", encoding="utf-8")
        (vault / "assets" / "ignored.png").write_text("not a note", encoding="utf-8")
        assert watcher.changed() == ["new.md"]
        (vault / "new.md").unlink()
        assert watcher.changed() == ["new.md"]
        assert watcher.changed() == []

    def test_tracker_reports_new_notes_and_links(self, vault: Path) -> None:
        tracker = ChangeTracker()
        first = ViewBuilder(GraphBuilder(vault).build()).build()
        assert tracker.compare(first) is None
        (vault / "ml" / "New.md").write_text("# New\nSee [[Attention]].", encoding="utf-8")
        second = ViewBuilder(GraphBuilder(vault).build()).build(tracker.positions)
        changes = tracker.compare(second)
        assert changes is not None
        assert [second.nodes[i].id for i in changes.new_nodes] == ["ml/New.md"]
        assert len(changes.new_edges) == 1
        old = {n.id: (n.x, n.y) for n in first.nodes}
        assert all((n.x, n.y) == old[n.id] for n in second.nodes if n.id in old)  # nothing jumped

    def test_server_serves_the_folder_locally(self, tmp_path: Path) -> None:
        (tmp_path / "graph.version").write_text("42", encoding="utf-8")
        server = LiveServer(tmp_path, port=0).start()
        try:
            url = server.url(tmp_path / "graph.version")
            assert url.startswith("http://127.0.0.1:")
            with urllib.request.urlopen(url, timeout=5) as response:
                assert response.read() == b"42"
        finally:
            server.stop()

    def test_settings_are_checked(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError):
            FolderWatcher(tmp_path, interval=0.01)
        with pytest.raises(ValueError):
            LiveServer(tmp_path, port=70000)


class TestCli:
    def test_graph_writes_every_format(self, vault: Path, tmp_path: Path) -> None:
        out = tmp_path / "out" / "g.html"
        code = App().run(["graph", str(vault), "-o", str(out), "--svg", "--json", "--report", "--title", "Mine"])
        assert code == 0
        for name in ("g.html", "g.svg", "g.json", "g-report.md"):
            assert (out.parent / name).is_file(), name

    def test_wiki_commands_without_ai(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        wiki = tmp_path / "w"
        assert App().run(["init", str(wiki)]) == 0
        assert App().run(["health", "--wiki", str(wiki), "--save"]) == 0
        assert (wiki / "wiki" / "lint-report.md").is_file()
        assert App().run(["graph", str(wiki)]) == 0
        assert (wiki / "graph" / "graph.html").is_file()
        assert "0 findings" in capsys.readouterr().out

    def test_missing_folder(self, tmp_path: Path) -> None:
        assert App().run(["graph", str(tmp_path / "nope")]) == 2

    def test_ai_commands_fail_cleanly_without_a_usable_sdk(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setitem(__import__("sys").modules, "anthropic", None)
        App().run(["init", str(tmp_path / "w")])
        start = time.perf_counter()
        assert App().run(["query", "anything", "--wiki", str(tmp_path / "w")]) == 3
        assert time.perf_counter() - start < 5
