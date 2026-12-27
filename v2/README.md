# Site generator

`build.py` turns `../docs/notes` into the website. It is normally run by `../build_site.py`;
see the main README for rebuilding and publishing.

- Series merges, topic merges and other editorial choices are in the config block at the top of `build.py`.
- `assets/`: the stylesheet, script and icon.
- `--flat` makes links name `index.html`, for previews without a web server.
