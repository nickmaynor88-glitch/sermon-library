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

## Collapsible sections

Every `##` section in a note is automatically wrapped in a collapsible
block at build time (source notes are never modified). The title/theme
summary above the first `##` heading stays visible; each section becomes
a click-to-expand block named after its heading. A right-aligned
"Expand all / Collapse all" button appears on notes with 2+ collapsible
sections, and collapsed content opens automatically when printing.
Search indexes everything, collapsed or not.

To change which sections start expanded, edit `DEFAULT_OPEN_SECTIONS`
at the top of `build_site.py` (section names, lowercase, e.g.
`{"main outline", "practical application"}`).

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

**Live site:** https://nickmaynor88-glitch.github.io/sermon-library/
**Repository:** https://github.com/nickmaynor88-glitch/sermon-library (public)

The site is served by GitHub Pages from the `gh-pages` branch. To republish
after rebuilding:

```
python build_site.py
```

then push `site/` to the `gh-pages` branch. In this environment,
`mkdocs gh-deploy` fails (the sandboxed Python cannot spawn `git`), so the
working procedure is a manual git push of the `site/` contents to `gh-pages`
— ask the Hermes agent to do it, or run these steps from a normal shell:

```
mkdocs gh-deploy   # works on a normal machine; pushes site/ to gh-pages
```