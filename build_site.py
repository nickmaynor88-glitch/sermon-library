#!/usr/bin/env python3
"""Build the Sermon Library static site from markdown notes.

Source of truth: the notes folder (default: C:\\Users\\Admin\\Desktop\\TempNotes).
Everything under docs/ and mkdocs.yml is GENERATED on each run.

Usage:
    python build_site.py [--source PATH] [--no-build]

After adding/editing notes in the source folder, just re-run this script.
"""
import argparse
import re
import shutil
import subprocess
import sys
import unicodedata
from collections import Counter, defaultdict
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
REPO_URL = "https://github.com/nickmaynor88-glitch/sermon-library"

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

FIM = re.compile(r"^---\s*\n(.*?)\n---", re.S)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Simple cross favicon (SVG) — regenerated into docs/ on every build.
FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#3f51b5"/><path d="M16 7v18M10 13h12" stroke="#fff" stroke-width="3.2" stroke-linecap="round" fill="none"/></svg>"""

# Sections that stay expanded by default (normalized: lowercase, alphanumerics only).
# Everything else in a note renders as a collapsible block; the title/theme
# summary above the first ## heading is always visible.
DEFAULT_OPEN_SECTIONS = {"main outline"}

# Expand-all/collapse-all toolbar + print handling, regenerated into docs/ each build.
EXPAND_ALL_JS = """(function () {
  function init() {
    var article = document.querySelector(".md-content article");
    if (!article) return;
    if (article.querySelectorAll("details").length < 2) return;
    var bar = document.createElement("div");
    bar.className = "expand-all-bar";
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "expand-all-btn";
    btn.textContent = "Expand all";
    bar.appendChild(btn);
    article.insertBefore(bar, article.firstChild);
    btn.addEventListener("click", function () {
      var all = article.querySelectorAll("details");
      var anyClosed = Array.prototype.some.call(all, function (d) { return !d.open; });
      Array.prototype.forEach.call(all, function (d) { d.open = anyClosed; });
      btn.textContent = anyClosed ? "Collapse all" : "Expand all";
    });
    window.addEventListener("beforeprint", function () {
      Array.prototype.forEach.call(article.querySelectorAll("details"), function (d) {
        d.setAttribute("data-prev-open", d.open ? "1" : "0");
        d.open = true;
      });
    });
    window.addEventListener("afterprint", function () {
      Array.prototype.forEach.call(article.querySelectorAll("details[data-prev-open]"), function (d) {
        d.open = d.getAttribute("data-prev-open") === "1";
        d.removeAttribute("data-prev-open");
      });
    });
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
"""

EXPAND_ALL_CSS = """.expand-all-bar {
  margin: 0 0 1em;
  text-align: right;
}
.expand-all-btn {
  font: inherit;
  font-size: .68rem;
  padding: .4em .9em;
  border: 1px solid rgba(0, 0, 0, .26);
  border-radius: .1rem;
  background: transparent;
  color: var(--md-default-fg-color--light, #555);
  cursor: pointer;
  transition: color .125s, border-color .125s;
}
.expand-all-btn:hover {
  color: var(--md-accent-fg-color, #4051b5);
  border-color: var(--md-accent-fg-color, #4051b5);
}
@media print {
  .expand-all-bar { display: none; }
}
"""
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


def md_link(rec, prefix="../notes/") -> str:
    # Links MUST target .md files, not directory URLs: MkDocs rewrites .md
    # links to correct relative URLs (relativedelta), but leaves directory-
    # style links as-is, which 404 on pages one directory deep.
    return f"[{rec['nav_title']}]({prefix}{rec['slug']}.md)"


def sort_key(r):
    return (r["iso"] or "0000-00-00",)


def write_browse_pages(records):
    by_speaker = defaultdict(list)
    by_series = defaultdict(list)
    by_year = defaultdict(list)
    by_book = defaultdict(list)
    for r in sorted(records, key=sort_key, reverse=True):
        by_speaker[r["speaker"]].append(r)
        if r["series"]:
            by_series[r["series"]].append(r)
        if r["year"]:
            by_year[r["year"]].append(r)
        for ref in r["scripture"]:
            ref_s = str(ref)
            ref_clean = re.sub(r"\s*\([^)]*\)\s*", " ", ref_s).strip(" .,;:-")
            m = re.match(r"^((?:[1-3IVX]+\s+)?[A-Za-z]+(?:\s+[A-Za-z]+)*?)\s*(?=[\d:])", ref_clean)
            book = (m.group(1) if m else ref_clean).strip() or ref_s
            by_book[book].append((ref_s, r))

    # speakers
    parts = ["# Browse by Speaker\n"]
    for name in sorted(by_speaker, key=lambda n: (-len(by_speaker[n]), n)):
        rs = by_speaker[name]
        parts.append(f"## {name} ({len(rs)})\n")
        for r in sorted(rs, key=sort_key, reverse=True):
            d = f" — {pretty_date(r['iso'])}" if r["iso"] else ""
            parts.append(f"- {md_link(r)}{d}")
        parts.append("")
    (DOCS / "browse" / "speakers.md").write_text("\n".join(parts), encoding="utf-8")

    # series
    parts = ["# Browse by Series\n"]
    for name in sorted(by_series, key=lambda n: (-len(by_series[n]), n)):
        rs = by_series[name]
        parts.append(f"## {name} ({len(rs)})\n")
        for r in sorted(rs, key=sort_key):
            d = f" — {pretty_date(r['iso'])}" if r["iso"] else ""
            parts.append(f"- {md_link(r)}{d}")
        parts.append("")
    (DOCS / "browse" / "series.md").write_text("\n".join(parts), encoding="utf-8")

    # scripture
    parts = ["# Browse by Scripture\n", "Messages grouped by the book of the Bible referenced in each note.\n"]
    for book in sorted(by_book, key=str.lower):
        entries = by_book[book]
        parts.append(f"## {book} ({len(entries)} references)\n")
        seen = set()
        for ref, r in sorted(entries, key=lambda x: x[1]["iso"] or "", reverse=True):
            if r["slug"] in seen:
                continue
            seen.add(r["slug"])
            d = f" — {pretty_date(r['iso'])}" if r["iso"] else ""
            parts.append(f"- **{ref}** — {md_link(r)}{d}")
        parts.append("")
    (DOCS / "browse" / "scripture.md").write_text("\n".join(parts), encoding="utf-8")

    # chronology
    parts = ["# Chronology\n", "Newest first.\n"]
    for year in sorted(by_year, reverse=True):
        rs = by_year[year]
        parts.append(f"## {year} ({len(rs)})\n")
        for r in sorted(rs, key=sort_key, reverse=True):
            d = pretty_date(r["iso"]) if r["iso"] else "Undated"
            sp = f" — {r['speaker']}" if r["speaker"] and r["speaker"] != "Unknown" else ""
            parts.append(f"- **{d}**{sp} — {md_link(r)}")
        parts.append("")
    undated = [r for r in records if not r["year"]]
    if undated:
        parts.append(f"## Undated ({len(undated)})\n")
        for r in sorted(undated, key=sort_key):
            parts.append(f"- {md_link(r)}")
        parts.append("")
    (DOCS / "browse" / "chronology.md").write_text("\n".join(parts), encoding="utf-8")

    # tags index (generated here; Material's tags plugin was removed — its
    # chips are decorative and it no longer generates linked tag pages)
    by_tag = defaultdict(list)
    for r in records:
        for t in r["tags"]:
            by_tag[str(t)].append(r)
    parts = ["# Browse by Topic\n", "Every topic tag used across the library.\n"]
    for tag in sorted(by_tag, key=lambda t: (-len(by_tag[t]), t.lower())):
        rs = by_tag[tag]
        parts.append(f"## {tag} ({len(rs)}) {{#{slugify(tag)}}}\n")
        for r in sorted(rs, key=sort_key, reverse=True):
            d = f" — {pretty_date(r['iso'])}" if r["iso"] else ""
            parts.append(f"- {md_link(r)}{d}")
        parts.append("")
    (DOCS / "browse" / "tags.md").write_text("\n".join(parts), encoding="utf-8")
    return by_year


def write_home(records, by_year):
    dates = [r["iso"] for r in records if r["iso"]]
    speakers = {r["speaker"] for r in records}
    series = {r["series"] for r in records if r["series"]}
    latest = sorted(records, key=sort_key, reverse=True)[:12]
    parts = [
        f"# {SITE_NAME}\n",
        f"**{len(records)} messages** from **{min(dates)[:4] if dates else '?'}–{max(dates)[:4] if dates else '?'}**"
        f" by **{len(speakers)} speakers**, in **{len(series)} series**.\n",
        "Use the **search box** (top right, or press `/`) to search every message full-text.",
        "Or browse:\n",
        "- [By speaker](browse/speakers.md)",
        "- [By series](browse/series.md)",
        "- [By scripture](browse/scripture.md)",
        "- [Chronologically](browse/chronology.md)",
        "- [By topic tag](browse/tags.md)\n",
        "## Latest messages\n",
    ]
    for r in latest:
        d = pretty_date(r["iso"]) if r["iso"] else "Undated"
        sp = f" · {r['speaker']}" if r["speaker"] and r["speaker"] != "Unknown" else ""
        parts.append(f"- **{d}**{sp} — {md_link(r, prefix='notes/')}")
    parts.append("")
    (DOCS / "index.md").write_text("\n".join(parts), encoding="utf-8")


def write_mkdocs(records, by_year):
    notes_nav = []
    for year in sorted(by_year, reverse=True):
        rs = sorted(by_year[year], key=sort_key, reverse=True)
        notes_nav.append({f"{year} ({len(rs)})": [{r["nav_title"]: f"notes/{r['slug']}.md"} for r in rs]})
    undated = [r for r in records if not r["year"]]
    if undated:
        notes_nav.append({f"Undated ({len(undated)})": [{r["nav_title"]: f"notes/{r['slug']}.md"} for r in sorted(undated, key=sort_key)]})

    cfg = {
        "site_name": SITE_NAME,
        "site_description": SITE_DESCRIPTION,
        "theme": {
            "name": "material",
            "language": "en",
            "favicon": "favicon.svg",
            "features": [
                "navigation.sections",
                "navigation.top",
                "search.suggest",
                "search.highlight",
                "search.share",
                "toc.follow",
            ],
            "palette": [
                {"scheme": "default", "toggle": {"icon": "material/lightbulb-auto", "name": "Switch theme"}},
                {"scheme": "slate", "toggle": {"icon": "material/lightbulb-auto", "name": "Switch theme"}},
            ],
        },
        "markdown_extensions": [
            {"toc": {"permalink": True}},
            "admonition",
            "attr_list",
            "pymdownx.blocks.details",
        ],
        "extra_javascript": ["assets/expand-all.js"],
        "extra_css": ["assets/expand-all.css"],
        "plugins": [
            "search",
        ],
        "nav": [
            {"Home": "index.md"},
            {
                "Browse": [
                    {"Speakers": "browse/speakers.md"},
                    {"Series": "browse/series.md"},
                    {"Scripture": "browse/scripture.md"},
                    {"Chronology": "browse/chronology.md"},
                    {"Tags": "browse/tags.md"},
                ]
            },
            {"Messages": notes_nav},
        ],
    }
    if SITE_URL:
        cfg["site_url"] = SITE_URL
    if REPO_URL:
        cfg["repo_url"] = REPO_URL
    header = (
        "# GENERATED by build_site.py — edit the source notes instead.\n"
        f"# Source folder: {DEFAULT_SOURCE}\n"
    )
    (PROJECT / "mkdocs.yml").write_text(header + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True, width=10000), encoding="utf-8")


# ----------------------------------------------------------------- main -----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default=DEFAULT_SOURCE)
    ap.add_argument("--no-build", action="store_true", help="generate docs only, skip mkdocs build")
    args = ap.parse_args()
    source = Path(args.source)
    if not source.is_dir():
        sys.exit(f"Source folder not found: {source}")

    records = load_records(source)
    if not records:
        sys.exit(f"No .md files found in {source}")

    if DOCS.exists():
        shutil.rmtree(DOCS)
    (DOCS / "notes").mkdir(parents=True)
    (DOCS / "browse").mkdir(parents=True)
    (DOCS / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (DOCS / "assets").mkdir(exist_ok=True)
    (DOCS / "assets" / "expand-all.js").write_text(EXPAND_ALL_JS, encoding="utf-8")
    (DOCS / "assets" / "expand-all.css").write_text(EXPAND_ALL_CSS, encoding="utf-8")

    used_slugs = set()
    for rec in records:
        write_note(rec, used_slugs)
    by_year = write_browse_pages(records)
    write_home(records, by_year)
    write_mkdocs(records, by_year)

    n_series = len({r["series"] for r in records if r["series"]})
    print(f"Generated docs for {len(records)} notes ({n_series} series, "
          f"{len({r['speaker'] for r in records})} speakers).")

    if args.no_build:
        return
    result = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "-f", str(PROJECT / "mkdocs.yml")],
        cwd=PROJECT, capture_output=True, text=True,
    )
    out = (result.stdout or "") + (result.stderr or "")
    for line in out.splitlines():
        if "WARNING" in line or "ERROR" in line or "Aborted" in line or "Doc build" in line or "build finished" in line.lower():
            print(line)
    if result.returncode != 0:
        print(out)
        sys.exit(result.returncode)
    print(f"\nSite built into: {PROJECT / 'site'}")


if __name__ == "__main__":
    main()