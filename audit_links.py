#!/usr/bin/env python3
"""Audit every internal link in the built site (site/**/*.html).

Run after build_site.py, before deploying. Exits non-zero if any internal
link resolves to a missing file. Root-relative links carrying the site_url
base path (e.g. /sermon-library/assets/...) are handled.

Usage: python audit_links.py [--site PATH]
"""
import argparse
import glob
import os
import re
import sys

SITE_BASE = "sermon-library"  # first path segment of site_url, if set


def resolve_segments(page_dir_parts, link):
    out = list(page_dir_parts)
    for p in link.split("/"):
        if p in ("", "."):
            continue
        if p == "..":
            if out:
                out.pop()
        else:
            out.append(p)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "site"))
    args = ap.parse_args()
    site = args.site

    broken = []
    total = 0
    pages = sorted(glob.glob(os.path.join(site, "**", "*.html"), recursive=True))
    for page in pages:
        rel = os.path.relpath(page, site)
        txt = open(page, encoding="utf-8", errors="replace").read()
        hrefs = re.findall(r'(?:href|src)="([^"]+)"', txt)
        page_dir = os.path.dirname(rel).replace("\\", "/").split("/")
        page_dir = [] if page_dir == ["."] else page_dir
        for link in hrefs:
            if link.startswith(("http://", "https://", "mailto:", "#", "data:", "javascript:")):
                continue
            total += 1
            path_part = link.split("#")[0].split("?")[0]
            if not path_part:
                continue
            if path_part.startswith("/"):
                segs = path_part.lstrip("/").split("/")
                if segs and segs[0] == SITE_BASE:
                    segs = segs[1:]
                if not segs:
                    continue
            else:
                segs = resolve_segments(page_dir, path_part)
            target = os.path.join(site, *segs)
            if path_part.endswith("/"):
                ok = os.path.isfile(os.path.join(target, "index.html"))
            elif os.path.isdir(target):
                ok = os.path.isfile(os.path.join(target, "index.html"))
            else:
                ok = os.path.isfile(target)
            if not ok:
                broken.append((rel.replace("\\", "/"), link))

    print(f"pages: {len(pages)} | internal links: {total} | broken: {len(broken)}")
    for b in broken[:30]:
        print("  BROKEN:", b[0], "->", b[1])
    if len(broken) > 30:
        print(f"  ... and {len(broken) - 30} more")
    sys.exit(1 if broken else 0)


if __name__ == "__main__":
    main()