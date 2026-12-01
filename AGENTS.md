# Instructions for coding agents (Copilot, Codex, Claude Code and others)

## Using it

To turn a folder of Markdown notes into a graph, follow `SKILL.md`. In short, from this folder,
with Python 3.11+ and `pydantic`, no install:

```
python -m constellations graph "<notes folder>" -o "<out>/notes-graph.html"
```

The HTML file is the whole export and works offline. No AI or key is needed for the graph.
`ingest`, `query`, `lint` and `--infer` call Claude and cost money: ask the user first.

## Changing it

- `constellations/graph/` reads notes and resolves links; `layout/` places them; `view/` sizes and
  colours them; `render/` writes HTML, SVG and JSON; `live/` is `watch`; `wiki/` and `ai/` are the
  wiki commands; `cli/` is the command line.
- The page is edited as `constellations/render/page/page.html`, `styles.css` and `app.js`;
  `render/html.py` joins them and embeds the fonts from `page/fonts/` (SIL OFL, see `OFL.txt`).
  The written page must never load anything from the internet.
- Run before every commit, and keep them all passing:

```
python -m pytest
ruff check constellations tests && ruff format --check constellations tests
python -m mypy
```

`tests/test_page.py` drives the page in Chromium and is skipped until
`pip install playwright && python -m playwright install chromium`. The AI tests use a fake client.
