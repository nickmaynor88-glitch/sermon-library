# Sermon Library

A searchable, shareable website built from the sermon/meeting notes in
`C:\Users\Admin\Desktop\TempNotes`.

## How it works

The notes folder is the **single source of truth**. The repository holds no
hand-edited notes:

- `build_site.py` reads every `.md` file from the source folder, cleans up the
  metadata (speaker names, series names, titles), and writes the result to `docs/notes`.
- It then runs `v2/build.py`, which turns those notes into the website in `site/`.
  The design lives in `v2/assets/`.
- `docs/` and `site/` are **generated**. Never edit them; the next build overwrites them.

## Rebuilding after adding or editing notes

One-time setup:

```
pip install pyyaml markdown-it-py ghp-import
```

Drop new `.md` files into the TempNotes folder (same frontmatter format), then:

```
python build_site.py
```

Or double-click **Rebuild-Sermon-Site.bat** on the Desktop. Without the TempNotes
folder, `python build_site.py --from-repo` builds from `docs/notes`.

To preview before publishing:

```
python -m http.server -d site 8000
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

## Sections on a message page

Every `##` section in a note becomes a section that opens and closes. The theme is
always visible, and **Main outline** starts open; to change which start open, edit
`OPEN_SECTIONS` at the top of `v2/build.py`. If a reader opens or closes a section,
their browser remembers it for the next message. Everything opens when printing.

## Metadata cleanup (done automatically at build time)

- Speaker name variants (`Ron (name from filename…)`, `Ron Locklear`) are
  normalized; merges are configured in `SPEAKER_MERGES` at the top of
  `build_site.py` — edit that dict to change or add merges.
- Series names are normalized (parentheticals stripped) and missing series are
  derived from part-numbered titles. Aliases live in `SERIES_ALIASES`, and series that
  belong together are merged in `SERIES_MERGES` at the top of `v2/build.py`.
- Notes with "Unknown"/"Untitled" placeholder titles are shown as
  "Message of <date>", or by the title in the file name if it has one, and get clean
  date-based URLs.
- **To fix metadata permanently**, edit the source note in TempNotes — the
  build always re-reads from there.

## Publishing

**Live site:** https://nickmaynor88-glitch.github.io/sermon-library/
**Repository:** https://github.com/nickmaynor88-glitch/sermon-library (public)

The site is served by GitHub Pages from the `gh-pages` branch. After rebuilding,
check the links and publish:

```
python audit_links.py
python -m ghp_import -n -p -m "Update site" site
```

Do not use `mkdocs gh-deploy`: the site no longer uses MkDocs.
