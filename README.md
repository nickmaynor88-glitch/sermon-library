# Sermon Library

A searchable, shareable website built from the sermon/meeting notes in
`C:\Users\Admin\Desktop\TempNotes`.

## How it works

The notes folder is the **single source of truth**. This project contains no
hand-edited content:

- `build_site.py` reads every `.md` file from the source folder, cleans up the
  metadata (speaker names, series names, titles), generates browse pages
  (speakers / series / scripture / chronology / topics), and builds the static
  site with [MkDocs Material](https://squidfunk.github.io/mkdocs-material/).
- `docs/` and `mkdocs.yml` are **generated** — never edit them; your edits will
  be overwritten on the next build.
- `site/` is the built website (what gets published).

## Rebuilding after adding or editing notes

Drop new `.md` files into the TempNotes folder (same frontmatter format), then:

```
python build_site.py
```

Or double-click **Rebuild-Sermon-Site.bat** on the Desktop.

To preview locally before publishing:

```
python -m mkdocs serve
```

then open http://127.0.0.1:8000

## Note format

Each note needs YAML frontmatter (the existing notes already have it):

```yaml
---
title: "Message Title"
date: 2025-07-05
speaker: "Ron"
series: ""            # optional
scripture: ["Acts 2:42"]
tags: [sermon, theology]
type: sermon-notes
status: draft
---
```

## Metadata cleanup (done automatically at build time)

- Speaker name variants (`Ron (name from filename…)`, `Ron Locklear`) are
  normalized; merges are configured in `SPEAKER_MERGES` at the top of
  `build_site.py` — edit that dict to change or add merges.
- Series names are normalized (parentheticals stripped) and missing series are
  derived from part-numbered titles. Aliases live in `SERIES_ALIASES`.
- Notes with "Unknown"/"Untitled" placeholder titles are shown as
  "Message of <date>" and get clean date-based URLs.
- **To fix metadata permanently**, edit the source note in TempNotes — the
  build always re-reads from there.

## Publishing

See the deploy section in the chat history, or run:

```
python build_site.py
python -m mkdocs gh-deploy
```

(after the GitHub repo has been created and connected — this pushes the built
site to the `gh-pages` branch, which GitHub Pages serves).