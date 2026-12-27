# Sermon Library redesign

A second version of the site, built from the same notes. Nothing here changes the live site:
the original `build_site.py`, `docs/` and the `gh-pages` branch are untouched.

    pip install pyyaml markdown-it-py
    python v2/build.py                          # from docs/notes into v2/site
    python v2/build.py --source "C:\path\to\TempNotes"
    python -m http.server -d v2/site            # then open http://localhost:8000

- `build.py`: reads notes, writes pages. Series merges, topic merges and other editorial choices are in the config block at the top.
- `assets/`: the stylesheet, script and icon.
- Page addresses are the same as the current site, so shared links keep working.
- Speaker, series and title clean-up is reused from `../build_site.py`.
