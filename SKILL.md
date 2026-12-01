---
name: constellations
description: Turn a folder of Markdown notes (an Obsidian vault, a docs folder, a wiki, any .md files) into one offline interactive HTML graph page, plus optional SVG, JSON and a Markdown report, by running this repo's code from source with no install. Also keeps an AI-maintained wiki (ingest, query, lint). Use whenever someone wants to see, map, graph, visualise or export their notes or docs and the links between them, find unlinked mentions or orphan notes, or build or check a wiki of linked pages, even if they never say "constellations".
---

# constellations

Runs from this folder. Nothing to install except `pydantic`, and no AI or key is needed to
draw a graph. Only `ingest`, `query`, `lint` and `graph --infer` call Claude.

## 1. Check Python

```
python --version                       # needs 3.11 or newer
python -c "import pydantic"            # if this fails: pip install pydantic
```

Use `python3` where `python` is not 3.11+. Optional, never required: `numpy`, `networkx`,
`pyyaml` (faster layout, better clusters, full YAML front matter).

## 2. Draw the graph

Run from this folder (the one holding this file), so `python -m constellations` finds the code.
Always pass absolute paths and `-o`: without `-o` the page is written to the current folder.

```
cd <this folder>
python -m constellations graph "<notes folder>" -o "<out>/notes-graph.html" --title "My notes"
```

It prints a line such as `379 notes, 297 links, 17 unlinked mentions, ...` and `wrote <file>`.
The HTML is the whole export: data, script, styles and fonts are inside it. It opens from disk in
any browser, with no server and no internet, and can be sent or attached as a single file.

Add as needed:

| Flag | What it adds |
|---|---|
| `--svg [FILE]` | a static picture (for docs, slides, a README) |
| `--json [FILE]` | the graph as JSON (nodes, edges, folders, clusters) |
| `--report [FILE]` | a Markdown report: most linked notes, orphans, unresolved links, mentions |
| `--no-html` | only the files asked for above |
| `--tags`, `--headings` | a node for each `#tag` / heading |
| `--all-files` | every file in the folder, not only the ones notes link to |
| `--no-unresolved`, `--no-mentions` | leave out links to missing notes / unlinked mentions |
| `--hidden` | include hidden files and folders (skipped by default) |
| `--no-text` | leave the note text out of the page (smaller file; the reader shows no text) |

`python -m constellations graph --help` lists every option.

Live view while editing notes: `python -m constellations watch "<notes folder>" -o "<out>/graph.html" --open`
serves the page at `http://127.0.0.1:8765/...`, rebuilds on every change and marks new notes green.
It keeps running; stop it when done.

Open a note or a path directly: `graph.html#note=folder/Note.md`, `#note=folder/Note.md&tab=links`,
`#path=a.md|b.md`.

## 3. Check the result before reporting

- The printed note count should match the number of `.md` files you expected. Far fewer usually
  means the wrong folder, or notes inside a dot-folder (add `--hidden`).
- Many "unresolved" links usually mean the notes use links to files outside the folder; that is
  information for the user, not an error.
- Give the user the absolute path of each file written, and the printed counts.

## 4. The wiki commands (AI, costs tokens)

Ask the user before running any of these: each call is billed to their Anthropic key.

```
python -m constellations init "<wiki>"                                  # raw/ wiki/ graph/ (free)
python -m constellations ingest "<source file>" --wiki "<wiki>"         # source -> wiki pages
python -m constellations query "question" --save --wiki "<wiki>"        # answer with [[citations]]
python -m constellations lint --save --wiki "<wiki>"                    # gaps, contradictions
python -m constellations health --wiki "<wiki>"                         # structure only (free)
python -m constellations graph "<notes>" --infer -o "<out>/graph.html"  # AI-suggested links
```

They need `pip install anthropic` and `ANTHROPIC_API_KEY`. PDF, Word and
PowerPoint sources also need `pip install markitdown`. Model: Claude Opus 5.5, changed with
`--model` or `$CONSTELLATIONS_MODEL`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `No module named constellations` | run from this folder, or set `PYTHONPATH` to it |
| `No module named pydantic` | `pip install pydantic` |
| `SyntaxError` or type errors at start | Python older than 3.11 |
| page written somewhere unexpected | pass `-o` with an absolute path |
| `anthropic` missing | only the AI commands need it; the graph does not |

Changing the code: see `AGENTS.md` for the layout and the checks to run.
