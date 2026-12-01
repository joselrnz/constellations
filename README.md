<img src="constellations/render/page/icon.svg" width="64" alt="">

# Constellations

See a folder of Markdown notes as a graph, and keep an AI-maintained wiki of linked pages.
Written from scratch; the wiki idea comes from [llm-wiki-agent](https://github.com/SamurAIGPT/llm-wiki-agent) (MIT).

![Dragging a note, opening one, colouring by cluster and searching, on the night-sky example](docs/demo.gif)

- **Graph** any notes folder: one offline HTML page (nothing loaded from the internet), plus SVG, JSON and a report.
  Reads `[[wikilinks]]` (with `#heading`, `|alias`, `folder/`), `[text](note.md)`, reference links, embeds and
  frontmatter aliases. Click a note to read it; drag one and its neighbours follow.
- **Colour by folder or cluster**: links inside a folder take its colour; a selected note's links take the colour of
  the note they lead to. "Unconnected" hides notes with no links.
- **Search** (`/`): a full-text index built in the page (title, tags, headings, path, text), ranked by BM25,
  matching word starts and one typo; every word must match. Results show the path and the matching sentence.
- **Unlinked mentions** (dotted grey): a note names another note's title without linking it. Found without AI;
  each comes with the sentence and a "Copy link" button.
- **Path between two notes**: "Path from here", then pick a second note; the shortest chain of links lights up.
- **Watch**: `constellations watch` rebuilds when a note changes, the open page reloads itself and keeps its place,
  and new notes and links are marked green. Notes already on screen never move.
- **AI-found links** (`--infer`): Claude suggests links the notes do not have yet, each with a reason and a sureness
  score; they show as dashed orange lines with a slider. Answers are cached, so reruns only ask about changed notes.
- **Wiki**: `ingest` turns a source into a source page plus entity and concept pages, `query` answers from the
  wiki with `[[citations]]`, `lint` finds broken links, orphans, contradictions and gaps.

## Install

```
pip install -e .            # graph and watch (needs pydantic)
pip install -e ".[all]"     # + AI commands, faster layout, PDF/Office ingest
pip install -e ".[dev]"     # + pytest, ruff, mypy, playwright
```

Or run without installing, from this folder: `python -m constellations ...`

Try it on the example notes: `python -m constellations graph examples/night-sky -o night-sky.html`, then open
`night-sky.html` in a browser.

Using an AI agent (Claude Code, Copilot, Codex)? `SKILL.md` tells it how to run this from source and
what to check; `AGENTS.md` covers changing the code.

## Use

```
constellations graph ~/notes --svg --report      # notes-graph.html, .svg, -report.md
constellations watch ~/notes --open              # live page at http://127.0.0.1:8765/...
constellations graph ~/notes --infer             # + AI-found links (costs tokens)

constellations init my-wiki                      # raw/  wiki/  graph/
constellations ingest raw/paper.pdf --wiki my-wiki
constellations query "What do the sources say about X?" --save --wiki my-wiki
constellations lint --save --wiki my-wiki        # health = the same without AI
```

Links into the page: `graph.html#note=folder/Note.md`, `#note=folder/Note.md&tab=links`, `#path=a.md|b.md`.

The AI commands use Claude Opus 5.5 (`--model` or `$CONSTELLATIONS_MODEL` to change it) with the key the Anthropic
SDK finds (`ANTHROPIC_API_KEY`).

## Checks

Run before every commit:

```
python -m pytest
ruff check constellations tests && ruff format --check constellations tests
python -m mypy
```

The AI tests use a fake client, so the suite needs no key and costs nothing. The page tests (`tests/test_page.py`)
drive the HTML in Chromium; they are skipped until `python -m playwright install chromium` has been run.

## Layout

```
constellations/
  graph/    notes to graph: parser, link resolution, mentions, builder, models
  layout/   positions (force layout) and clusters
  view/     what the page draws, colours, the written report
  render/   HTML, SVG and JSON exporters; page/ holds page.html, styles.css, app.js and fonts/
  live/     watch: folder watcher, change tracker, local server
  wiki/     the wiki folder: pages, index, log
  ai/       the parts that ask Claude: client, link finder, ingest, query, lint
  cli/      the `constellations` command, one class per subcommand
examples/   night-sky: 30 small notes to try it on
docs/       the demo GIF
tests/      pytest suite
```

## License

MIT, see `LICENSE`. The fonts embedded in each page, Host Grotesk and Azeret Mono, are under the
SIL Open Font License 1.1 (`constellations/render/page/fonts/OFL.txt`).
