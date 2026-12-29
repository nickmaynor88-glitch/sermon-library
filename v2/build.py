#!/usr/bin/env python3
"""Build the redesigned Sermon Library.

    python v2/build.py                      # reads docs/notes, writes v2/site
    python v2/build.py --source C:/...      # reads the original notes folder instead
    python v2/build.py --flat               # links name index.html (previews without a web server)

Page addresses match the current site, so links people have already shared keep working.
Notes are never modified. Editorial choices live in the config block below.
"""
import argparse
import html
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import quote

import yaml
from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import build_site as legacy  # noqa: E402  (shared speaker/series/title clean-up)

# ---------------------------------------------------------------- config ---
SITE_NAME = "Sermon Library"
SITE_URL = legacy.SITE_URL
# Old page address -> new one, so links already shared keep working.
MOVED = {
    "undated-ordinary-people-living-extraordinary-lives-bearing-fruit-for-god-part-2": "2025-05-04-ordinary-people-living-extraordinary-lives-bearing-fruit-for-god-part-2",
    "2022-03-26-shamar-ezer-part-3": "2023-03-26-shamar-ezer-part-3",
}

BIBLE_VERSION = "NASB1995"  # translation opened by scripture links

# Series label -> the series it belongs to ("" = not a series).
SERIES_MERGES = {
    "1 Peter study": "1 Peter",
    "2 Peter 1 — Relational Transformation": "2 Peter 1: Relational Transformation",
    "Closing of the divine enlightenment study → launch of 'Relationships define us'": "The Story of Divine Enlightenment",
    "The Divine Story of Revelation and Enlightenment": "The Story of Divine Enlightenment",
    "Ephesians series (reviewed as context); this message centers on Romans 6:6–8:13": "Ephesians",
    "Genesis — the roles of men and women": "Masculinity & Femininity",
    "Masculinity & Femininity study": "Masculinity & Femininity",
    "Masculinity & femininity / marriage series": "Masculinity & Femininity",
    "Ordinary People Living Extraordinary Lives — Part 2": "Ordinary People Living Extraordinary Lives",
    "Discipling children": "Discipling Children",
    "Teaching on the church": "Teaching on the Church",
    "PFF": "",
}
# Title pattern -> series, for notes whose own label is missing or different.
SERIES_BY_TITLE = [
    (r"^Shamar & Ezer", "Shamar & Ezer"),
    (r"^Fighting the Battle of Sin", "Sanctification"),
]
UNNUMBERED_SERIES = {"Open Meeting"}  # a kind of gathering, not a sequence
IGNORED_TAGS = {"sermon", "theology"}  # on every note, so they say nothing
TAG_MERGES = {"father's-day": "fathers-day", "body of Christ": "church", "the-church": "church"}
# slug -> theme line, where the automatic pick reads badly (wording is from the note's own introduction)
THEMES = {
    "2025-02-09-a-contrite-sinners-prayer-for-pardon-psalm-51": "Psalm 51 is the model of repentance: David, confronted by the prophet Nathan after his sin with Bathsheba, looks backward at his sin with total honesty and pleads for pardon \"according to\" God's unchanging lovingkindness; midway the psalm turns forward to a clean heart, restored joy, and right sacrifice.",
    "2023-10-22-positional-truth-made-practical": "Believers are perfected positionally in Christ, but that positional truth must become practical reality: putting off the old self and putting on the likeness of Christ through obedience to the Word, applied concretely to children, young people, marriage, and the church.",
    "2023-07-16-the-insidious-sin": "Greed — the insidious sin of the Tenth Commandment, \"thou shalt not covet\" — works harm slowly and subtly until it possesses us, and the only safe answer is to be rich toward God by treasuring and investing in what lasts beyond the grave.",
}
OPEN_SECTIONS = {"main outline"}

BIBLE = [  # division, cloth colour, books as "Name|Spine label|other names"
    ("Law", "linen", "Genesis|Genesis|Gen;Exodus|Exodus|Ex,Exod;Leviticus|Leviticus|Lev;Numbers|Numbers|Num;Deuteronomy|Deut|Deut"),
    ("History", "blue", "Joshua|Joshua|Josh;Judges|Judges|Judg;Ruth|Ruth|;1 Samuel|1 Sam|1 Sam;2 Samuel|2 Sam|2 Sam;1 Kings|1 Kings|1 Kgs;2 Kings|2 Kings|2 Kgs;1 Chronicles|1 Chron|1 Chron,1 Chr;2 Chronicles|2 Chron|2 Chron,2 Chr;Ezra|Ezra|;Nehemiah|Neh|Neh;Esther|Esther|Esth"),
    ("Poetry", "scarlet", "Job|Job|;Psalm|Psalms|Psalms,Ps,Pss;Proverbs|Proverbs|Prov;Ecclesiastes|Eccles|Eccl,Eccles;Song of Solomon|Song|Song of Songs,Song"),
    ("Prophets", "purple", "Isaiah|Isaiah|Isa;Jeremiah|Jeremiah|Jer;Lamentations|Lament|Lam;Ezekiel|Ezekiel|Ezek;Daniel|Daniel|Dan;Hosea|Hosea|Hos;Joel|Joel|;Amos|Amos|;Obadiah|Obadiah|Obad;Jonah|Jonah|;Micah|Micah|Mic;Nahum|Nahum|Nah;Habakkuk|Habak|Hab;Zephaniah|Zeph|Zeph;Haggai|Haggai|Hag;Zechariah|Zech|Zech;Malachi|Malachi|Mal"),
    ("Gospels", "scarlet", "Matthew|Matthew|Matt;Mark|Mark|;Luke|Luke|;John|John|"),
    ("Acts", "blue", "Acts|Acts|"),
    ("Paul’s letters", "linen", "Romans|Romans|Rom;1 Corinthians|1 Cor|1 Cor;2 Corinthians|2 Cor|2 Cor;Galatians|Galatians|Gal;Ephesians|Ephesians|Eph;Philippians|Philip|Phil;Colossians|Coloss|Col;1 Thessalonians|1 Thess|1 Thess,1 Thes;2 Thessalonians|2 Thess|2 Thess,2 Thes;1 Timothy|1 Tim|1 Tim;2 Timothy|2 Tim|2 Tim;Titus|Titus|;Philemon|Philem|Philem,Phlm"),
    ("Other letters", "purple", "Hebrews|Hebrews|Heb;James|James|Jas;1 Peter|1 Peter|1 Pet;2 Peter|2 Peter|2 Pet;1 John|1 John|1 Jn;2 John|2 John|2 Jn;3 John|3 John|3 Jn;Jude|Jude|"),
    ("Revelation", "scarlet", "Revelation|Rev|Rev"),
]
ONE_CHAPTER = {"Obadiah", "Philemon", "2 John", "3 John", "Jude"}

DIVISIONS, BOOKS, NAMES, SPINE, CLOTH = [], [], {}, {}, {}
for div, cloth, raw in BIBLE:
    names = []
    for item in raw.split(";"):
        name, spine, alt = item.split("|")
        names.append(name)
        BOOKS.append(name)
        SPINE[name], CLOTH[name] = spine, cloth
        for n in [name] + [a for a in alt.split(",") if a]:
            NAMES[n.lower()] = name
    DIVISIONS.append((div, cloth, names))
_alts = "|".join(re.escape(n).replace(r"\ ", r"\s") for n in sorted(NAMES, key=len, reverse=True))
VERSES = r"\d{1,3}(?:[-–]\d{1,3}(?![\d:])|:\d{1,3}(?:\s?[-–]\s?\d{1,3}(?::\d{1,3})?)?(?:,\s?\d{1,3}(?:[-–]\d{1,3})?(?![\d:]|\s[A-Z][a-z]))*)?"
REF_RE = re.compile(rf"\b({_alts})\.?\s({VERSES})(?!\d)", re.I)
BOOK_RE = re.compile(rf"\b({_alts})\b", re.I)

esc = lambda s: html.escape(str(s), quote=True)
slug = legacy.slugify
md = MarkdownIt("commonmark", {"html": False, "typographer": True}).enable(["table", "replacements", "smartquotes"])


# --------------------------------------------------------------- reading ---
def split_sections(body):
    """Return (introduction, [(heading, markdown)]) from a source or generated note."""
    body = re.sub(r"\n---\n+\*\*Topics:\*\*.*\s*$", "\n", body)
    body = re.sub(r"^/// details \| (.*)$", r"## \1", body, flags=re.M)
    body = re.sub(r"^(///|    open: true)[ \t]*$", "", body, flags=re.M)
    body = re.sub(r"\A\s*# .*\n", "", body)
    if not re.search(r"^## ", body, re.M):  # a few notes use "#" for their sections
        body = re.sub(r"^# ", "## ", body, flags=re.M)
    parts = re.split(r"^## +(.*)$", body, flags=re.M)
    return parts[0].strip(), [(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


ABOUT_SOURCE = re.compile(
    r"transcript|file ?name|source file|\btitle\b|surname|scribe|placeholder|speaker (is |was )?identified|"
    r"^\W*(date|speaker|congregation|series)\W*:|taken from the file", re.I)


def plain(text):
    text = re.sub(r"^\s*(>|-|\*(?!\*))\s*", "", text, flags=re.M)
    text = re.sub(r"\*\*|__|`|(?<!\w)[*_]|[*_](?!\w)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


THEME_LABEL = re.compile(r"(?:main theme|core message|central theme|core theme|core point|theme)(?: \([^)]*\))?\s*(?:is that|is:|is|:)\s*", re.I)


def summarise(intro):
    """The message's theme, without remarks about titles, filenames and transcripts."""
    found = []
    for raw in re.split(r"\n\s*\n|\n(?=\s*[-*] )", intro):
        raw = re.sub(r"^\s*(>|-|\*(?!\*))\s*", "", raw.strip(), flags=re.M)
        label = re.match(r"\*\*(.+?)\*\*", raw)
        if label and not THEME_LABEL.search(plain(raw)):  # a bold restatement of the title
            raw = raw[label.end():]
        text = re.sub(r"\s*\([^()]*(?:transcript|file ?name|title)[^()]*\)", "", plain(raw), flags=re.I)
        text = re.sub(r"^\s*(\([^)]*\)\s*)?[—:.–-]+\s*", "", text)
        m = THEME_LABEL.search(text)
        text = text[m.end():] if m else text
        keep = [x for x in re.split(r"(?<=[.!?”\"])\s+(?=[A-Z“\"(])", text) if not ABOUT_SOURCE.search(x)]
        out = " ".join(keep).strip()
        if len(out) >= 60 and not re.fullmatch(r"\([^()]*\)", out):
            found.append((0 if m else 1, len(found), out))
    if not found:
        return ""
    out = min(found)[2]
    return out[0].upper() + out[1:]


def curly(text):
    text = re.sub(r"(^|[\s(\[—–-])\"", r"\1“", text).replace('"', "”")
    return re.sub(r"(^|[\s(\[—–“-])'", r"\1‘", text).replace("'", "’")


def shorten(text, n):
    if len(text) <= n:
        return text
    cut = text[:n]
    stop = max(cut.rfind(". "), cut.rfind("; "), cut.rfind(" — "))
    return cut[:stop].rstrip(" ;—") + ("." if cut[stop] != "." else "") if stop > n * .55 else cut.rsplit(" ", 1)[0].rstrip(",;:—") + "…"


def clean_title(title, source_name):
    if title.startswith(("Message of ", "Untitled message")):
        stem = re.sub(r"\s*\([^)]*\)\s*$", "", Path(source_name).stem).strip()
        if stem and not re.match(r"(?i)unknown|untitled|message|\d", stem):
            title = re.sub(r"\s+[-—]\s+", ": ", stem, count=1)
    title = re.sub(r"\s*\((?:untitled|proposed)[^)]*\)", "", title, flags=re.I)
    title = re.sub(r"\s-\s", " — ", title).replace("Mother's Day! —", "Mother's Day:")
    return curly(title).replace(" — ", "\u00a0— ").strip()


def parse_refs(raws):
    refs = []
    for raw in raws:
        book = None
        text = re.sub(r"\([^)]*\)", "", str(raw))
        for part in re.split(r"\s*[;/]\s*", text):
            m = BOOK_RE.search(part)
            if m:
                book = NAMES[re.sub(r"\s", " ", m.group(1).lower())]
                part = part[m.end():]
            if not book:
                continue
            n = re.match(r"\.?\s*(\d+)(?::(\d+))?(?:\s*[-–]\s*(\d+)(:)?)?", part)
            ch, v, last = (int(n[1]), int(n[2] or 0), int(n[1])) if n else (0, 0, 0)
            if n and n[3] and (n[4] or not n[2]):
                last = int(n[3])
            label = re.sub(r"\s+", " ", part).strip(" .,") if n else ""
            refs.append({"book": book, "ch": ch, "v": v, "last": max(ch, last), "label": f"{book} {label}".strip()})
    return refs


def load(source):
    files = sorted(source.glob("*.md"))
    if not files:
        sys.exit(f"No .md files found in {source}")
    generated = "source_file:" in files[0].read_text(encoding="utf-8")[:4000]
    if generated:
        recs = []
        for p in files:
            fm, body = legacy.parse_note(p)
            recs.append(dict(fm=fm, body=body, iso=legacy.clean_date(fm.get("date")), speaker=fm["speaker"],
                             series=fm.get("series") or "", scripture=fm.get("scripture") or [], tags=fm.get("tags") or [],
                             title=fm["title"], src=fm["source_file"], slug=p.stem))
    else:
        recs, used = legacy.load_records(source), set()
        for r in recs:
            r["title"], r["src"] = r["display"], r["path"].name
            anon = r["title"].startswith(("Message of ", "Untitled message"))
            stem = f"{r['iso'] or 'undated'}-{'message' if anon else slug(r['title'])}"
            s, n = stem, 2
            while s in used:
                s, n = f"{stem}-{n}", n + 1
            used.add(s)
            r["slug"] = s

    out = []
    for r in recs:
        title = clean_title(r["title"], r["src"])
        series = SERIES_MERGES.get(r["series"], r["series"])
        for pat, name in SERIES_BY_TITLE:
            if re.search(pat, r["title"]):
                series = name
        intro, sections = split_sections(r["body"])
        summary = curly(THEMES.get(r["slug"]) or summarise(intro))
        speakers = [s.strip() for s in r["speaker"].split("/") if s.strip() and s.strip() != "Unknown"]
        tags = sorted({TAG_MERGES.get(str(t), str(t)) for t in r["tags"]} - IGNORED_TAGS)
        tags = [t for t in tags if not re.fullmatch(rf"({_alts})(\s\d+)?", t.replace("-", " "), re.I)]  # Scripture covers these
        d = date.fromisoformat(r["iso"]) if r["iso"] else None
        out.append(dict(title=title, series=series.replace("'", "’"), intro=intro, sections=sections, summary=summary,
                        speakers=speakers, tags=tags, date=d, iso=r["iso"] or "", slug=r["slug"], refs=parse_refs(r["scripture"])))
    out.sort(key=lambda r: (r["iso"], r["slug"]), reverse=True)
    return out


def part_no(rec):
    m = re.search(r"(?:part|pt\.?|message)\s*(\d+)", rec["title"], re.I)
    return int(m[1]) if m else None


def order_series(recs):
    by_date = sorted(recs, key=lambda r: (r["iso"] or "9999", r["slug"]))
    parts = [part_no(r) for r in by_date]
    if parts.count(None) == 1 and 1 not in parts:
        parts[parts.index(None)] = 1
    if None not in parts and len(set(parts)) == len(parts):
        return [r for _, r in sorted(zip(parts, by_date), key=lambda x: x[0])]
    return by_date


# ------------------------------------------------------------- rendering ---
class Site:
    def __init__(self, recs, out, flat, audio):
        self.audio = audio  # {"base": web address of the recordings, "files": {slug: file name}}
        self.recs, self.out, self.tail = recs, out, "index.html" if flat else ""
        self.by_book = defaultdict(list)
        for r in recs:
            for b in dict.fromkeys(x["book"] for x in r["refs"]):
                self.by_book[b].append(r)
        groups = defaultdict(list)
        for r in recs:
            if r["series"]:
                groups[r["series"]].append(r)
        self.series = {k: order_series(v) for k, v in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))}
        self.by_speaker = defaultdict(list)
        for r in recs:
            for s in r["speakers"]:
                self.by_speaker[s].append(r)
        self.speakers = sorted(self.by_speaker, key=lambda s: (-len(self.by_speaker[s]), s))

    # links are written relative to each page, so the site works from any folder
    def url(self, root, path, frag=""):
        return f"{root}{path}{'/' if path else ''}{self.tail}{'#' + frag if frag else ''}" or "./"

    def note(self, root, r, frag=""):
        return self.url(root, f"notes/{r['slug']}", frag)

    def page(self, path, title, body, desc="", band="", cls="", nav=""):
        root = "../" * len([p for p in path.split("/") if p])
        links = "".join(
            f'<a href="{self.url(root, p)}"{" aria-current=page" if nav == p else ""}>{t}</a>'
            for t, p in [("Messages", "browse/chronology"), ("Scripture", "browse/scripture"), ("Series", "browse/series"),
                         ("Speakers", "browse/speakers"), ("Topics", "browse/tags")])
        full = f"{title} | {SITE_NAME}" if path else SITE_NAME
        doc = f"""<!doctype html>
<html lang="en" data-root="{root}" data-tail="{self.tail}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<link rel="canonical" href="{SITE_URL}/{path + '/' if path else ''}">
<link rel="icon" href="{root}assets/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}assets/icon-180.png">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Gentium+Book+Plus:ital,wght@0,400;0,700;1,400&family=Hanken+Grotesk:wght@400..700&display=swap">
<link rel="stylesheet" href="{root}assets/site.css">
<script>try{{var t=localStorage.getItem("sl-theme"),z=localStorage.getItem("sl-size");if(t)document.documentElement.dataset.theme=t;if(z)document.documentElement.style.setProperty("--read",z)}}catch(e){{}}</script>
</head>
<body class="{cls}">
<a class="skip" href="#main">Skip to content</a>
<header class="band">
<div class="wrap bar">
<a class="brand" href="{self.url(root, '')}"><svg viewBox="4 5 24 22" aria-hidden="true"><path d="M5 11h5v14H5z" fill="#ece3ee"/><path d="M11 5h10v20H11z" fill="#d42a42"/><path d="M22 9h5v16h-5z" fill="#5f8fe3"/><path d="M15 8h2v3h3v2h-3v8h-2v-8h-3v-2h3z" fill="#fff"/><path d="M4 25h24v2H4z" fill="#b98bb3"/></svg>{SITE_NAME}</a>
<nav aria-label="Main">{links}</nav>
<button class="find" data-search><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"/><path d="m13 13 5 5"/></svg><span>Search</span><kbd>/</kbd></button>
<button class="theme" data-theme-toggle aria-label="Switch between light and dark"><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path class="half" d="M10 3a7 7 0 0 1 0 14z"/></svg></button>
</div>
{band}
</header>
<main id="main">
{body}
</main>
<footer><div class="wrap">Notes prepared from message transcripts. Where a transcript was unclear, the note says so.</div></footer>
<dialog id="search" aria-label="Search every message">
<form method="dialog"><input id="q" type="search" placeholder="Words, a phrase, or a passage like Romans 8" aria-label="Search" autocomplete="off" enterkeyhint="search"><button>Close</button></form>
<div class="facets" id="facets" hidden></div>
<div id="hits" aria-live="polite"></div>
</dialog>
<script src="{root}assets/site.js" defer></script>
</body>
</html>
"""
        target = self.out / path / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(doc, encoding="utf-8")

    def shelf(self, root):
        def group(div, cloth, books):
            spines = ""
            for b in books:
                n = len(self.by_book[b])
                name = "Psalms" if b == "Psalm" else b
                inner = f'<b>{n or ""}</b><span>{esc(SPINE[b])}</span>'
                if n:
                    spines += (f'<a class="spine {cloth}" style="--n:{n}" href="{self.url(root, "browse/scripture", slug(b))}" '
                               f'data-book="{slug(b)}" title="{name}: {n} message{"s" * (n > 1)}" aria-label="{name}, {n} message{"s" * (n > 1)}">{inner}</a>')
                else:
                    spines += f'<span class="spine none" title="{name}: no messages yet">{inner}</span>'
            return f'<div class="division" style="--k:{len(books)}"><div class="books">{spines}</div><p>{div}</p></div>'
        cut = 4
        rows = [DIVISIONS[:cut], DIVISIONS[cut:]]
        return '<div class="shelf">' + "".join(
            f'<div class="row" aria-label="{n}">' + "".join(group(*g) for g in row) + "</div>"
            for n, row in zip(["Old Testament", "New Testament"], rows)) + "</div>"

    def when(self, r, weekday=False, short=False):
        if not r["date"]:
            return "Undated"
        d = r["date"]
        return f"{d:%A}, {d:%B} {d.day}, {d.year}" if weekday else f"{d:%b} {d.day}, {d.year}" if short else f"{d:%B} {d.day}, {d.year}"

    def row(self, root, r, extra="", label=None):
        who = " and ".join(r["speakers"]) or "Speaker not named"
        data = (f' data-speaker="{esc("|".join(slug(s) for s in r["speakers"]) or "not-named")}" data-year="{r["iso"][:4] or "undated"}"'
                f' data-book="{"|".join(dict.fromkeys(slug(x["book"]) for x in r["refs"]))}"') if extra == "filter" else ""
        lead = f'<span class="ref">{esc(label)}</span>' if label else ""
        return (f'<li{data}><a href="{self.note(root, r)}">{lead}<strong>{esc(r["title"])}</strong>'
                f'<span class="meta"><span>{esc(who)}</span><time>{self.when(r, short=True)}</time></span></a></li>')

    # ---- message pages
    def link_refs(self, htm):
        def swap(m):
            book = NAMES[re.sub(r"\s", " ", m[1].lower())]
            q = f"{book} {m[2]}".replace(" ", "+").replace("–", "-").replace(":", "%3A").replace(",", "%2C")
            return f'<a class="v" href="https://www.biblegateway.com/passage/?search={q}&amp;version={BIBLE_VERSION}" target="_blank" rel="noopener">{m[0]}</a>'
        out, depth = [], 0
        for tok in re.split(r"(<[^>]+>)", htm):
            if tok.startswith("<"):
                depth += tok.startswith("<a ") - (tok == "</a>")
                out.append(tok)
            else:
                out.append(tok if depth else REF_RE.sub(swap, tok))
        return "".join(out)

    def related(self, r):
        weights = Counter(t for x in self.recs for t in x["tags"])
        mine = {(x["book"], c) for x in r["refs"] for c in range(x["ch"], x["last"] + 1) if x["ch"]}
        scored = []
        for o in self.recs:
            if o is r or (r["series"] and o["series"] == r["series"]):
                continue
            theirs = {(x["book"], c) for x in o["refs"] for c in range(x["ch"], x["last"] + 1) if x["ch"]}
            shared = sorted(mine & theirs, key=lambda k: (BOOKS.index(k[0]), k[1]))
            tags = set(r["tags"]) & set(o["tags"])
            score = 2 * len(shared) / (1 + len(theirs) ** .5) + sum(3 / weights[t] ** .5 for t in tags)
            if score:
                why = ("Both use " + ", ".join(f"{b} {c}" for b, c in shared[:2])) if shared else "Both on " + ", ".join(sorted(tags)).replace("-", " ")
                scored.append((score, o["iso"], o, why))
        return [(o, why) for _, _, o, why in sorted(scored, key=lambda x: (-x[0], x[1]))[:3]]

    def message(self, i, r):
        root = "../../"
        who = " and ".join(f'<a href="{self.url(root, "browse/speakers", slug(s))}">{esc(s)}</a>' for s in r["speakers"]) or "Speaker not named"
        ser = self.series.get(r["series"], [])
        pos = ser.index(r) if ser else 0
        numbered = len(ser) > 1 and r["series"] not in UNNUMBERED_SERIES
        series_line = ""
        if r["series"]:
            link = f'<a href="{self.url(root, "browse/series", slug(r["series"]))}">{esc(r["series"])}</a>'
            series_line = f'<p class="in-series">Message {pos + 1} of {len(ser)} in {link}</p>' if numbered else f'<p class="in-series">Series: {link}</p>'
        seen, chips = set(), ""
        for x in r["refs"]:
            if x["label"] in seen:
                continue
            seen.add(x["label"])
            chips += f'<li><a class="{CLOTH[x["book"]]}" href="{self.url(root, "browse/scripture", slug(x["book"]))}">{esc(x["label"])}</a></li>'
        n = len(seen)
        passages = f'<ul class="passages{" many" if n > 8 else ""}" aria-label="Passages">{chips}</ul>' + (
            f'<button class="more-passages" data-passages>Show all {n} passages</button>' if n > 8 else "") if chips else ""
        band = f"""<div class="wrap head">
<button class="ribbon" data-save aria-pressed="false" data-slug="{r['slug']}" data-title="{esc(r['title'])}" data-meta="{esc(' and '.join(r['speakers']))}"><svg viewBox="0 0 40 120" preserveAspectRatio="none" aria-hidden="true"><path d="M0 0h40v120L20 102 0 120z"/></svg><span>Save</span></button>
<h1>{esc(r['title'])}</h1>
<p class="by">{who}<span>{self.when(r, True)}</span></p>
{series_line}{passages}
</div>"""
        secs, nav = "", ""
        ids = set()
        sections = list(r["sections"])
        # keep the note's full opening whenever the theme line leaves some of it out
        if len(plain(r["intro"])) > len(r["summary"]) + len(r["title"]) + 40:
            sections.append(("Original introduction", r["intro"]))
        r["index"] = [["Theme", "theme", r["summary"]]] if r["summary"] else []
        for head, text in sections:
            sid = slug(head)
            while sid in ids:
                sid += "-2"
            ids.add(sid)
            kind = re.sub(r"[^a-z ]", "", head.lower()).strip()
            body = self.link_refs(md.render(text))
            top = len(re.findall(r"^[-*] ", text, re.M))
            unit = "passage" if "scripture ref" in kind else "quote" if "quote" in kind else "term" if "definition" in kind else "step" if "application" in kind else ""
            count = f'<small>{top} {unit}{"s" * (top > 1)}</small>' if unit and top else ""
            cls = "quotes" if "quote" in kind else "outline" if "outline" in kind else "source" if re.search("transcript|source|introduction", kind) else "plain"
            head_t = {"Key Definitions / Theological Concepts": "Key terms", "Memorable Quotes": "Memorable quotes", "Main Outline": "Main outline",
                      "Practical Application": "Practical application", "Key Scripture References": "Scripture references"}.get(head, curly(head[0] + re.sub(r"\b(Notes?|Flags?|Quality|Omissions|Completeness|Fidelity|Gaps|Caveats|Source|Other|References|Mentioned|Flagged|Closing|Remarks)\b", lambda m: m[0].lower(), head[1:])))
            opened = " open" if kind in OPEN_SECTIONS else ""
            secs += f'<details id="{sid}" class="sec {cls}" data-kind="{esc(kind)}"{opened}><summary><h2>{esc(head_t)}</h2>{count}</summary><div class="text">{body}</div></details>\n'
            nav += f'<li><a href="#{sid}">{esc(head_t)}</a></li>'
            if head != "Original introduction":
                r["index"].append([head_t, sid, plain(text)])
        r["quotes"] = [q for h, t in r["sections"] if "quote" in h.lower() for q in re.findall(r'^- "([^"\[\]…(]{50,170}[.!?])"\s*$', t, re.M)]
        lead = f'<p class="lead" id="theme">{self.link_refs(esc(r["summary"]))}</p>' if r["summary"] else ""
        tags = "".join(f'<a href="{self.url(root, "browse/tags", slug(t))}">{esc(t.replace("-", " "))}</a>' for t in r["tags"])
        tags = f'<p class="tags">Topics: {tags}</p>' if tags else ""
        serbox = ""
        if len(ser) > 1:
            items = "".join(f'<li{" aria-current=true" if o is r else ""}><a href="{self.note(root, o)}">{esc(o["title"])}</a><time>{self.when(o, short=True)}</time></li>' for o in ser)
            tag = "ol" if numbered else "ul"
            serbox = f'<section class="series-box"><h2>{"The whole series" if numbered else "More from this series"}</h2><{tag}>{items}</{tag}></section>'
        rel = "".join(self.row(root, o, label=why) for o, why in self.related(r))
        rel = f'<section><h2>Related messages</h2><ul class="list">{rel}</ul></section>' if rel else ""
        older = self.recs[i + 1] if i + 1 < len(self.recs) else None
        newer = self.recs[i - 1] if i else None
        pn = "".join(f'<a class="{c}" href="{self.note(root, o)}"><span>{t}</span>{esc(o["title"])}</a>' for o, c, t in [(older, "older", "Earlier"), (newer, "newer", "Later")] if o)
        name = self.audio.get("files", {}).get(r["slug"])
        player = ""
        if name:
            src = esc(self.audio["base"].rstrip("/") + "/" + quote(name.replace("\\", "/")))
            speeds = "".join(f'<option value="{x}"{" selected" if x == 1 else ""}>{x}×</option>' for x in (0.75, 1, 1.25, 1.5, 1.75, 2))
            player = (f'<div class="listen"><div class="wrap"><h2>Listen</h2><audio controls preload="none" src="{src}" data-slug="{r["slug"]}"></audio>'
                      f'<div class="play-tools"><button data-skip="-15">Back 15s</button><button data-skip="30">Ahead 30s</button>'
                      f'<label>Speed <select data-speed>{speeds}</select></label></div><p role="status" hidden></p></div></div>')
        body = f"""{player}<div class="wrap read">
<aside class="rail"><nav aria-label="On this page"><ul>{nav}</ul></nav>
<div class="tools"><button data-expand>Open all</button><button data-size="-1" aria-label="Smaller text">A−</button><button data-size="1" aria-label="Larger text">A+</button><button data-copy>Copy link</button><button data-print>Print</button></div></aside>
<article>{lead}
{secs}{tags}</article>
</div>
<div class="after"><div class="wrap">{serbox}{rel}<nav class="pn" aria-label="Earlier and later messages">{pn}</nav></div></div>"""
        self.page(f"notes/{r['slug']}", r["title"], body, shorten(r["summary"], 200), band, "note")

    # ---- browse pages
    def simple_band(self, title, sub, extra=""):
        return f'<div class="wrap head"><h1>{title}</h1><p class="sub">{sub}</p>{extra}</div>'

    def browse(self):
        undated = "" if all(r["iso"] for r in self.recs) else '<option value="undated">Undated</option>'
        root = "../../"
        recs = self.recs
        # messages
        opts = lambda pairs: "".join(f'<option value="{v}">{esc(t)}</option>' for v, t in pairs)
        years = sorted({r["iso"][:4] for r in recs if r["iso"]}, reverse=True)
        speakers = [(slug(s), f"{s} ({len(self.by_speaker[s])})") for s in self.speakers]
        if any(not r["speakers"] for r in recs):
            speakers.append(("not-named", "Not named"))
        months = defaultdict(list)
        for r in recs:
            months[f"{r['date']:%B %Y}" if r["date"] else "Undated"].append(r)
        lists = "".join(f'<section class="month"><h2>{m}</h2><ul class="list">{"".join(self.row(root, r, "filter") for r in rs)}</ul></section>' for m, rs in months.items())
        body = f"""<div class="filters"><div class="wrap"><form id="filters">
<label>Title<input type="search" id="f-title" placeholder="Any word" autocomplete="off"></label>
<label>Speaker<select id="f-speaker"><option value="">Anyone</option>{opts(speakers)}</select></label>
<label>Year<select id="f-year"><option value="">Any year</option>{opts((y, y) for y in years)}{undated}</select></label>
<label>Book<select id="f-book"><option value="">Any book</option>{opts((slug(b), b) for b in BOOKS if self.by_book[b])}</select></label>
<button type="reset">Clear</button></form></div></div>
<div class="wrap months"><p id="count" role="status">{len(recs)} messages, newest first</p>{lists}<p class="empty" hidden>No message matches all of these. Clear a filter, or <button data-search>search the full text</button>.</p></div>"""
        self.page("browse/chronology", "Messages", body, "Every message, newest first.", self.simple_band("Messages", "Every message, newest first. To search inside the notes, use Search."), "messages", "browse/chronology")
        # scripture
        body = ""
        for b in BOOKS:
            rows = []
            for r in self.by_book[b]:
                xs = sorted({(x["ch"], x["v"], x["label"]) for x in r["refs"] if x["book"] == b})
                nums = [x[2][len(b):].strip() for x in xs]
                rows.append((xs[0][0] or 999, xs[0][1], r, f"{b} " + "; ".join(k for k in nums if k) if any(nums) else b))
            if rows:
                rows.sort(key=lambda x: (x[0], x[1], x[2]["iso"]))
                name = "Psalms" if b == "Psalm" else b
                body += (f'<section class="book" id="{slug(b)}"><h2><i class="{CLOTH[b]}"></i>{name}<small>{len(rows)} message{"s" * (len(rows) > 1)}</small></h2>'
                         f'<ul class="list">{"".join(self.row(root, r, label=lab) for _, _, r, lab in rows)}</ul></section>')
        self.page("browse/scripture", "Scripture", f'<div class="wrap books-list"><button id="all-books" hidden>Show every book</button>{body}</div>', "Messages by the book of the Bible they use, in Bible order.",
                  self.simple_band("Scripture", "Choose a book. Messages are listed by chapter and verse.", self.shelf(root)), "scripture", "browse/scripture")
        # series
        many = [(k, v) for k, v in self.series.items() if len(v) > 1]
        one = [(k, v) for k, v in self.series.items() if len(v) == 1]
        span = lambda v: self.span(v)
        body = "".join(f'<section class="ser" id="{slug(k)}"><div><h2>{esc(k)}</h2><p>{len(v)} messages<br>{span(v)}</p></div>'
                       f'<{"ul" if k in UNNUMBERED_SERIES else "ol"} class="list">{"".join(self.row(root, r) for r in v)}</{"ul" if k in UNNUMBERED_SERIES else "ol"}></section>' for k, v in many)
        single = "".join(f'<li id="{slug(k)}"><a href="{self.note(root, v[0])}"><span class="ref">{esc(k)}</span><strong>{esc(v[0]["title"])}</strong><span class="meta"><time>{self.when(v[0], short=True)}</time></span></a></li>' for k, v in one)
        self.page("browse/series", "Series", f'<div class="wrap">{body}<section class="ser"><div><h2>Single messages</h2><p>Series with only one message in the library</p></div><ul class="list">{single}</ul></section></div>',
                  "Message series, in the order they were given.", self.simple_band("Series", "In the order the messages were given."), "", "browse/series")
        # speakers
        body = ""
        for s in self.speakers:
            rs = self.by_speaker[s]
            top = Counter(b for r in rs for b in {x["book"] for x in r["refs"]}).most_common(3)
            often = "<br>Most used: " + ", ".join("Psalms" if b == "Psalm" else b for b, _ in top) if len(rs) > 4 else ""
            more = f'<p><a class="btn" href="{self.url(root, "browse/chronology", "speaker=" + slug(s))}">All {len(rs)} messages</a></p>' if len(rs) > 5 else ""
            body += (f'<section class="ser" id="{slug(s)}"><div><h2>{esc(s)}</h2><p>{len(rs)} message{"s" * (len(rs) > 1)}<br>{span(rs)}{often}</p>{more}</div>'
                     f'<ul class="list">{"".join(self.row(root, r) for r in rs[:5])}</ul></section>')
        self.page("browse/speakers", "Speakers", f'<div class="wrap">{body}</div>', "Messages by speaker.", self.simple_band("Speakers", "Messages two people shared are listed under both."), "", "browse/speakers")
        # topics
        by_tag = defaultdict(list)
        for r in recs:
            for t in r["tags"]:
                by_tag[t].append(r)
        order = sorted(by_tag, key=str.lower)
        cloud = "".join(f'<a href="#{slug(t)}" style="--s:{min(len(by_tag[t]), 6)}">{esc(t.replace("-", " "))}</a>' for t in order)
        body = "".join(f'<section class="ser tight" id="{slug(t)}"><div><h2>{esc(t.replace("-", " ").capitalize() if t.islower() else t)}</h2></div><ul class="list">{"".join(self.row(root, r) for r in by_tag[t])}</ul></section>' for t in order)
        tagged = sum(1 for r in recs if r["tags"])
        self.page("browse/tags", "Topics", f'<div class="wrap">{body}</div>', "Messages by topic.",
                  self.simple_band("Topics", f"{tagged} of {len(recs)} messages have topics so far. Search covers all of them.", f'<p class="cloud">{cloud}</p>'), "", "browse/tags")

    def span(self, rs):
        ds = sorted(r["date"] for r in rs if r["date"])
        a, b = f"{ds[0]:%B %Y}", f"{ds[-1]:%B %Y}"
        return a if a == b else f"{a} to {b}"

    def home(self):
        root, recs = "", self.recs
        years = [r["iso"][:4] for r in recs if r["iso"]]
        band = f"""<div class="wrap head hero"><div><h1>Take a book off the shelf</h1>
<p class="sub">{len(recs)} messages from {min(years)} to {max(years)}. The taller the spine, the more messages use that book.</p></div>
<button class="bigfind" data-search><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"/><path d="m13 13 5 5"/></svg>Search words, a phrase or a passage</button>
{self.shelf(root)}</div>"""
        new = recs[0]
        quotes = [[q, r["speakers"][0] if r["speakers"] else "", r["title"], r["slug"]] for r in recs for q in r["quotes"][:1]]
        quotes_json = json.dumps(quotes, ensure_ascii=False).replace("</", "<\\/")
        multi = [(k, v) for k, v in self.series.items() if len(v) > 1 and k not in UNNUMBERED_SERIES][:8]
        ser = "".join(f'<li><a href="{self.url(root, "browse/series", slug(k))}"><strong>{esc(k)}</strong><span>{len(v)} messages, {self.span(v)}</span></a></li>' for k, v in multi)
        top = len(self.by_speaker[self.speakers[0]])
        spk = "".join(f'<li><a href="{self.url(root, "browse/speakers", slug(s))}"><span>{esc(s)}</span><i style="width:{max(2, 100 * len(self.by_speaker[s]) / top):.0f}%"></i><b>{len(self.by_speaker[s])}</b></a></li>' for s in self.speakers)
        body = f"""<section class="wrap yours" id="yours" hidden></section>
<section class="wrap latest"><div class="newest"><h2>Newest message</h2><a href="{self.note(root, new)}"><h3>{esc(new['title'])}</h3></a>
<p class="by">{esc(' and '.join(new['speakers']))}<span>{self.when(new)}</span></p><p class="lead">{esc(shorten(new['summary'], 340))}</p><a class="btn" href="{self.note(root, new)}">Read the notes</a></div>
<div><h2>Before that</h2><ul class="list">{"".join(self.row(root, r) for r in recs[1:7])}</ul><p><a class="btn quiet" href="{self.url(root, 'browse/chronology')}">All {len(recs)} messages</a></p></div></section>
<section class="said"><div class="wrap"><blockquote id="quote"></blockquote><button id="another">Another quote</button></div></section>
<section class="wrap two"><div><h2>Series</h2><ul class="tiles">{ser}</ul><p><a class="btn quiet" href="{self.url(root, 'browse/series')}">All series</a></p></div>
<div><h2>Speakers</h2><ul class="bars">{spk}</ul></div></section>
<script type="application/json" id="quotes">{quotes_json}</script>"""
        self.page("", SITE_NAME, body, f"{len(recs)} sermon and meeting notes, searchable by word, passage, series and speaker.", band, "home")

    def build(self):
        for i, r in enumerate(self.recs):
            self.message(i, r)
        self.browse()
        self.home()
        shutil.copytree(HERE / "assets", self.out / "assets", dirs_exist_ok=True)
        index = [dict(u=r["slug"], t=r["title"], d=self.when(r, short=True), y=r["iso"][:4], s=" and ".join(r["speakers"]), r=r["series"],
                      p=[[slug(x["book"]), x["ch"], x["last"], x["v"], x["label"]] for x in r["refs"]], x=r["index"]) for r in self.recs]
        books = {n: slug(b) for n, b in NAMES.items()}
        (self.out / "assets" / "search.json").write_text(json.dumps(dict(books=books, notes=index), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        # pages whose address changed: send old links on to the new address
        for old, new in MOVED.items():
            if new in {r["slug"] for r in self.recs}:
                to = f"../{new}/{self.tail}"
                (self.out / "notes" / old).mkdir()
                (self.out / "notes" / old / "index.html").write_text(
                    f'<!DOCTYPE html>\n<html lang="en"><meta charset="utf-8"><title>This message has moved</title>\n'
                    f'<link rel="canonical" href="{SITE_URL}/notes/{new}/"><meta http-equiv="refresh" content="0; url={to}">\n'
                    f'<p>This message has moved. <a href="{to}">Go to the message</a></p></html>\n', encoding="utf-8")
        self.page("404", "Page not found", '<div class="wrap"><p class="lead">That address does not match a message. <button data-search>Search the library</button></p></div>', band=self.simple_band("Page not found", ""))
        # GitHub Pages serves /404.html at any depth, so it needs full addresses
        nf = (self.out / "404" / "index.html").read_text(encoding="utf-8").replace('="../', f'="{SITE_URL}/')
        (self.out / "404.html").write_text(nf, encoding="utf-8")
        shutil.rmtree(self.out / "404")
        paths = [""] + [f"browse/{p}/" for p in ("chronology", "scripture", "series", "speakers", "tags")] + [f"notes/{r['slug']}/" for r in self.recs]
        (self.out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                              + "".join(f"<url><loc>{SITE_URL}/{p}</loc></url>\n" for p in paths) + "</urlset>\n", encoding="utf-8")
        (self.out / ".nojekyll").write_text("")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=Path, default=ROOT / "docs" / "notes")
    ap.add_argument("--out", type=Path, default=HERE / "site")
    ap.add_argument("--flat", action="store_true")
    ap.add_argument("--audio", type=Path, default=ROOT / "audio.json", help="which recording belongs to which message")
    a = ap.parse_args()
    recs = load(a.source)
    audio = json.loads(a.audio.read_text(encoding="utf-8")) if a.audio.exists() else {}
    if audio.get("files") and not audio.get("base"):
        print("audio.json has no web address for the recordings (\"base\") yet, so no players were added")
        audio = {}
    for slug in sorted(set(audio.get("files", {})) - {r["slug"] for r in recs}):
        print(f"audio.json lists a recording for a page that does not exist: {slug}")
    if a.out.exists():
        if any(a.out.iterdir()) and not any((a.out / f).exists() for f in (".nojekyll", "search/search_index.json")):  # ours, or the old MkDocs build
            sys.exit(f"{a.out} holds something this script did not build; choose another --out")
        shutil.rmtree(a.out)
    a.out.mkdir(parents=True)
    site = Site(recs, a.out, a.flat, audio)
    site.build()
    print(f"Built {len(recs)} messages, {len(site.series)} series, {len(site.speakers)} speakers into {a.out}")
    for r in recs:
        if not r["summary"]:
            print("  no theme found:", r["slug"])


if __name__ == "__main__":
    main()
