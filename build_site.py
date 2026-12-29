#!/usr/bin/env python3
"""Build the Sermon Library site from markdown notes.

Source of truth: the notes folder (default: C:\\Users\\Admin\\Desktop\\TempNotes).
Everything under docs/ is GENERATED on each run; v2/build.py then turns it into site/.

Usage:
    python build_site.py [--source PATH] [--from-repo] [--no-build]

After adding/editing notes in the source folder, just re-run this script.
"""
import argparse
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter
from datetime import date, datetime
from pathlib import Path

import yaml

PROJECT = Path(__file__).resolve().parent
DOCS = PROJECT / "docs"
DEFAULT_SOURCE = r"C:\Users\Admin\Desktop\TempNotes"

# ---------------------------------------------------------------- config ---
SITE_NAME = "Sermon Library"
SITE_DESCRIPTION = "A searchable library of sermon and meeting notes."
SITE_URL = "https://nickmaynor88-glitch.github.io/sermon-library"

# Editorial merges for series names (keys are lowercase, parentheses stripped).
# Adjust or add entries here if two series should be one.
SERIES_ALIASES = {
    "joseph character study": "The Story of Joseph",
    "the shamar and the ezer": "Shamar & Ezer",
}

# Editorial merges for speaker names (exact match -> canonical).
# Only merge variants you're confident are the same person.
# NOTE: "Scott" and "Scott Kitchens" are kept separate on purpose —
# Scott Kitchens names himself in the transcript; "Scott" entries give no surname.
SPEAKER_MERGES = {
    "Ron Locklear": "Ron",   # transcript itself identifies him as Ron Locklear
    "Gordon Byrd": "Gordon",
    "Kevin Scott": "Kevin",
}

# Corrections to single notes, by source file name. They are applied on every build,
# so the source notes can stay as they are. "text" replaces wording in the note itself.
CORRECTIONS = {
    'Ordinary People Living Extraordinary Lives — Bearing Fruit for God (Part 2).md': {
        "date": "2025-05-04",
        "text": [('the filename prefix "05425" does not yield a reliable date, so the date field is left as "Unknown."',
                  'the date (May 4, 2025) is taken from the name of the recording.')],
    },
    'Shamar & Ezer — Part 3.md': {
        "date": "2023-03-26",
        "text": [('so it may be a typo for 03.26.23; the filename is preserved as given',
                  'so it is treated here as a typo for 03.26.23, a Sunday')],
    },
    "Lot's Life Lesson - The Gift of Godly Guardians.md": {
        "speaker": "Brian Maunsell",
        "text": [('- Speaker is not identified in the transcript. The filename says "Brian," but the speaker refers to "Brian" in the third person, so the speaker is likely not Brian.',
                  '- Speaker is not identified in the transcript. The filename says "Brian"; the "Brian" he mentions is someone else in the congregation.')],
    },
}

FIM = re.compile(r"^---\s*\n(.*?)\n---", re.S)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Sections that stay expanded by default (normalized: lowercase, alphanumerics only).
# Everything else in a note renders as a collapsible block; the title/theme
# summary above the first ## heading is always visible.
DEFAULT_OPEN_SECTIONS = {"main outline"}

PART_RE = re.compile(
    r"\s*[\u2014\u2013\-]?\s*\(?\s*(?:part|pt\.?|message|msg\.?|#)\s*\d+\s*\)?\s*$",
    re.I,
)


# ---------------------------------------------------------------- helpers ---
def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", text)[:80] or "message"


def parse_note(path: Path):
    """Return (frontmatter dict, body text). Tolerates malformed frontmatter."""
    txt = path.read_text(encoding="utf-8", errors="replace")
    m = FIM.match(txt)
    if not m:
        return {}, txt
    try:
        fm = yaml.safe_load(m.group(1)) or {}
        if not isinstance(fm, dict):
            fm = {}
    except yaml.YAMLError:
        fm = {}
        for line in m.group(1).splitlines():
            km = re.match(r"^(\w+):\s*(.*)$", line)
            if km:
                fm[km.group(1)] = km.group(2).strip().strip('"')
    return fm, txt[m.end():]


def clean_date(raw):
    if isinstance(raw, (date, datetime)):
        return raw.strftime("%Y-%m-%d") if not isinstance(raw, datetime) else raw.date().strftime("%Y-%m-%d")
    s = str(raw or "").strip().strip('"').strip()
    return s if DATE_RE.match(s) else None


def norm_speaker(raw) -> str:
    s = str(raw or "").strip().strip('"').strip()
    # text before the first "(" or YAML-comment leftover, then strip titles
    s = re.split(r"\s*\(|\s#|\s{2,}", s)[0]
    s = re.sub(r"^(dr|mr|mrs|ms|pastor|bro\.?|sister|ev|rev)\.?\s+", "", s, flags=re.I)
    return s.strip(" .,;:-") or "Unknown"


def norm_series(raw) -> str:
    s = str(raw or "").strip().strip('"').strip()
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)  # drop trailing parenthetical
    s = s.strip(" .,;:-")
    key = s.lower()
    return SERIES_ALIASES.get(key, s)


JUNK_BASES = {"", "unknown", "untitled", "untitled message", "tbd", "n/a", "none"}


def is_junk_base(base: str) -> bool:
    b = base.strip().lower()
    return b in JUNK_BASES or b.startswith(("message of ", "untitled message"))


def title_base(title: str) -> str:
    """Strip part/message markers and trailing parentheticals for series matching."""
    t = title.strip().strip('"')
    prev = None
    while prev != t:
        prev = t
        t = PART_RE.sub("", t)
        t = re.sub(r"\s*\([^)]*\)\s*$", "", t)
        t = t.rstrip(" \u2014\u2013" + "-").strip()
    return t


def pretty_date(iso: str) -> str:
    dt = datetime.strptime(iso, "%Y-%m-%d")
    return f"{dt.strftime('%B')} {dt.day}, {dt.year}"


def display_title(fm, iso_date) -> str:
    t = str(fm.get("title") or "").strip().strip('"')
    placeholder = (
        not t
        or re.match(r"(?i)^(unknown|untitled)\b", t)
        or "no title" in t.lower()
        or "not stated" in t.lower()
        or "not given" in t.lower()
    )
    if placeholder:
        if iso_date:
            return f"Message of {pretty_date(iso_date)}"
        return "Untitled message"
    return t


def merge_speakers(records):
    """Apply the SPEAKER_MERGES config map (variant -> canonical)."""
    for r in records:
        r["speaker"] = SPEAKER_MERGES.get(r["speaker"], r["speaker"])


# ---------------------------------------------------------------- collect ---
def load_records(source: Path):
    records = []
    for path in sorted(source.glob("*.md")):
        fm, body = parse_note(path)
        fix = CORRECTIONS.get(path.name, {})
        fm = {**fm, **{k: v for k, v in fix.items() if k != "text"}}
        for old, new in fix.get("text", []):
            body = body.replace(old, new)
        iso = clean_date(fm.get("date"))
        rec = {
            "path": path,
            "fm": fm,
            "body": body,
            "iso": iso,
            "year": iso[:4] if iso else None,
            "speaker": norm_speaker(fm.get("speaker")),
            "series": norm_series(fm.get("series")),
            "title_raw": str(fm.get("title") or "").strip().strip('"'),
            "scripture": fm.get("scripture") or [],
            "tags": fm.get("tags") or [],
        }
        rec["display"] = display_title(fm, iso)
        records.append(rec)
    merge_speakers(records)

    # --- series pass 1: canonical set from existing non-empty values
    known = {r["series"] for r in records if r["series"]}
    # --- series pass 2: derive for empty ones
    derived_bases = Counter()
    for r in records:
        if r["series"]:
            continue
        base = title_base(r["title_raw"] or r["display"])
        base = SERIES_ALIASES.get(base.lower(), base)
        if is_junk_base(base):
            continue
        r["_derived_base"] = base
        derived_bases[base] += 1
    # bases shared by 2+ notes count as a series even if never declared
    for base, n in derived_bases.items():
        if n >= 2 and not is_junk_base(base) and base.lower() not in {k.lower() for k in known}:
            known.add(base)
    for r in records:
        if r["series"]:
            continue
        base = r.pop("_derived_base", "")
        if not base:
            continue
        bl = base.lower()
        for k in known:
            kl = k.lower()
            if bl == kl or (len(bl) > 12 and (bl.startswith(kl) or kl.startswith(bl))):
                r["series"] = k
                break
        r.pop("_derived_base", None)
    return records


# ------------------------------------------------------------- writers -----
def make_sections_collapsible(body: str) -> str:
    """Wrap each ## section's content in a collapsible /// details block.

    Content before the first ## heading (the title/theme summary) stays
    visible. Sections listed in DEFAULT_OPEN_SECTIONS render expanded.
    Verified syntax for pymdownx.blocks.details: start marker
    `/// details | Heading`, optional 4-space-indented `open: true`
    (unindented or --- fenced YAML does NOT parse), end marker `///`.
    """
    lines = body.splitlines()
    h2_idx = [i for i, l in enumerate(lines) if l.startswith("## ")]
    if not h2_idx:
        return body
    out = lines[: h2_idx[0]]
    for s, start in enumerate(h2_idx):
        end = h2_idx[s + 1] if s + 1 < len(h2_idx) else len(lines)
        heading = lines[start][3:].strip()
        norm = re.sub(r"[^a-z0-9 ]", "", heading.lower()).strip()
        while out and not out[-1].strip():
            out.pop()
        out.append("")
        if s > 0:
            # close the previous section's block BEFORE the next start marker —
            # an unclosed block swallows following same-type blocks as NESTED
            # children (pymdownx.blocks nesting), instead of siblings
            out.append("///")
            out.append("")
        out.append(f"/// details | {heading}")
        if norm in DEFAULT_OPEN_SECTIONS:
            out.append("    open: true")
        out.append("")
        out.extend(lines[start + 1 : end])
    while out and not out[-1].strip():
        out.pop()
    out.append("")
    out.append("///")
    return "\n".join(out) + "\n"


def write_note(rec, used_slugs) -> str:
    iso, disp = rec["iso"], rec["display"]
    if disp.startswith(("Message of ", "Untitled message")):
        base_slug = iso or "undated"
        stem = f"{base_slug}-message"
    else:
        stem = f"{iso or 'undated'}-{slugify(disp)}"
    slug, n = stem, 2
    while slug in used_slugs:
        slug = f"{stem}-{n}"
        n += 1
    used_slugs.add(slug)
    # keep nav titles unique within a year group
    rec["slug"] = slug
    rec["nav_title"] = disp

    out_fm = {
        "title": disp,
        "date": iso or rec["fm"].get("date") or "Unknown",
        "speaker": rec["speaker"],
        "series": rec["series"],
        "scripture": rec["scripture"],
        "tags": rec["tags"],
        "type": rec["fm"].get("type") or "sermon-notes",
        "status": rec["fm"].get("status") or "draft",
        "source_file": rec["path"].name,
    }
    body = make_sections_collapsible(rec["body"])
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            lines[i] = f"# {disp}"
            break
    else:
        lines.insert(0, f"# {disp}")
    # clickable topic footer linking to the tags index
    tags = [str(t) for t in rec["tags"] if str(t)]
    if tags:
        links = " · ".join(
            f"[{t}](../browse/tags.md#{slugify(t)})" for t in tags
        )
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "", "---", "", f"**Topics:** {links}"]
    fm_text = yaml.safe_dump(out_fm, sort_keys=False, allow_unicode=True, width=1000).strip()
    (DOCS / "notes" / f"{slug}.md").write_text(
        f"---\n{fm_text}\n---\n\n" + "\n".join(lines).lstrip("\n"), encoding="utf-8"
    )
    return slug


# ----------------------------------------------------------------- main -----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--from-repo", action="store_true",
                    help="build from the notes already in docs/notes instead of the source folder")
    ap.add_argument("--no-build", action="store_true", help="refresh docs/notes only, skip building the site")
    args = ap.parse_args()

    if not args.from_repo:
        source = Path(args.source)
        if not source.is_dir():
            sys.exit(f"Source folder not found: {source}")
        records = load_records(source)
        if not records:
            sys.exit(f"No .md files found in {source}")
        if DOCS.exists():
            shutil.rmtree(DOCS)
        (DOCS / "notes").mkdir(parents=True)
        used_slugs = set()
        for rec in records:
            write_note(rec, used_slugs)
        print(f"Refreshed docs/notes with {len(records)} notes.")

    if args.no_build:
        return
    sys.exit(subprocess.run([sys.executable, str(PROJECT / "v2" / "build.py"),
                             "--out", str(PROJECT / "site")], cwd=PROJECT).returncode)


if __name__ == "__main__":
    main()
