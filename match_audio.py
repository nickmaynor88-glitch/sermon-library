#!/usr/bin/env python3
"""Match recordings to messages and report how sure each match is. Changes nothing by default.

    python match_audio.py --folder "C:\\Users\\Admin\\Music\\sermon-mp3s"
    python match_audio.py --names list.txt        # one file name per line, instead of a folder
    ... --csv report.csv                          # also save the report
    ... --write --min 90                          # record matches at 90 or above in audio.json

Confidence is a rule-based estimate from the date, speaker and title. It does not listen to the audio.
"""
import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
AUDIO = {".mp3", ".m4a", ".wav", ".aac", ".ogg", ".wma", ".flac"}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
STOP = set("the a an of in to and for with his him our your my is are on at by from part pt message msg sunday sermon audio mp3 "
           "open meeting recording new edited final untitled no title stated transcript".split())


def words(s):
    return {w for w in re.findall(r"[a-z]+", s.lower().replace("'", "").replace("’", "")) if len(w) > 2 and w not in STOP}


def clean(path):
    """The name alone: no folder, extension or [video id], and plain characters for the look-alikes downloads use."""
    stem = re.sub(r"\.\w+$", "", re.split(r"[\\/]", path)[-1])
    stem = re.sub(r"\s*\[[\w-]{11}\]$", "", stem)
    return stem.translate(str.maketrans({"⧸": "/", "：": ":", "＂": '"', "？": "?"}))


def find_date(stem):
    """(date, rest of the name), reading US order: month, day, year."""
    tries = [
        (r"(?<!\d)(20\d\d)[-._ ]?([01]\d)[-._ ]?([0-3]\d)(?!\d)", lambda m: (m[1], m[2], m[3])),
        (r"(?<!\d)(\d{1,2})\s?[-._/ ]\s?(\d{1,2})\s?[-._/ ]\s?(20\d\d|\d\d)(?!\d)", lambda m: (m[3], m[1], m[2])),
        (r"(?<!\d)([01]\d)([0-3]\d)(20\d\d|\d\d)(?!\d)", lambda m: (m[3], m[1], m[2])),
        (r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d|\d\d)(?!\d)", lambda m: (m[3], MONTHS[m[1].lower()], m[2])),
    ]
    for pat, get in tries:
        for m in re.finditer(pat, stem, re.I):
            y, mo, d = map(int, get(m))
            try:
                return date(y + 2000 if y < 100 else y, mo, d), stem[:m.start()] + " " + stem[m.end():]
            except ValueError:
                continue
    return None, stem


def part(s):
    m = re.search(r"\b(?:part|pt|message|msg)\.?\s*(\d)\b", s, re.I)
    return m and int(m[1])


def load_notes():
    notes = []
    for p in sorted((ROOT / "docs" / "notes").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        fm = yaml.safe_load(text[4:].split("\n---\n", 1)[0])
        iso = str(fm["date"])
        title = str(fm["title"]) + " " + re.sub(r"\([^)]*\)|\.md$", "", fm.get("source_file", ""))
        notes.append(dict(slug=p.stem, title=fm["title"], words=words(title), speaker=fm["speaker"],
                          date=date.fromisoformat(iso) if re.fullmatch(r"\d{4}-\d\d-\d\d", iso) else None))
    return notes


def score(f, n, names):
    """(confidence, reason) for one recording against one message."""
    why, who = [], set(re.findall(r"[a-z]+", n["speaker"].lower())) & names
    heard = f["who"]
    speaker = 0 if not heard or not who else 1 if heard & who else -1
    common = f["words"] & n["words"]
    title = len(common) / len(f["words"]) if f["words"] and n["words"] else 0
    a, b = f["date"], n["date"]
    if a and b:
        gap = abs((a - b).days)
        if a == b:
            c = 92
            why.append("same date")
        elif gap == 1:
            c = 55
            why.append("one day apart")
        elif (a.month, a.day) == (b.month, b.day):
            c = 50
            why.append(f"same day, different year ({a.year} and {b.year})")
        elif gap <= 7 and title >= .6 and len(common) > 1:
            c = 50
            why.append(f"{gap} days apart")
        else:
            return 0, ""
    elif title >= .6 and len(common) > 1:
        c = 50
        why.append("no date to compare")
    else:
        return 0, ""
    if speaker == 1:
        c += 5
        why.append("same speaker")
    elif speaker == -1:
        c -= 30
        why.append("different speaker")
    if title >= .5:
        c += round((6 if a == b and a else 25) * title)
        why.append("title words agree")
    p, q = part(f["stem"]), part(n["title"])
    if p and q:
        c += 5 if p == q else -20
        why.append("same part number" if p == q else "different part number")
    return max(5, min(c, 99)), ", ".join(why)


def match(files, notes):
    names = {w for n in notes for w in re.findall(r"[a-z]+", n["speaker"].lower())} - {"unknown"}
    for f in files:
        f["date"], rest = find_date(f["stem"])
        f["who"] = set(re.findall(r"[a-z]+", rest.lower())) & names
        f["words"] = words(rest) - names
    pairs = []
    for i, f in enumerate(files):
        for j, n in enumerate(notes):
            c, why = score(f, n, names)
            if c:
                pairs.append((c, i, j, why))
    used_f, used_n, rows = set(), set(), []
    for c, i, j, why in sorted(pairs, key=lambda x: (-x[0], x[1], x[2])):
        if i in used_f or j in used_n:
            continue
        # a rival is another free message for this file, or another free file for this message
        rival = max([p[0] for p in pairs if (p[1] == i) != (p[2] == j) and p[1] not in used_f and p[2] not in used_n] or [0])
        twins = [f["name"] for k, f in enumerate(files) if k != i and k not in used_f and f["date"]
                 and (f["date"], f["words"], f["who"]) == (files[i]["date"], files[i]["words"], files[i]["who"]) and files[i]["words"]]
        if twins:
            why += ", saved twice under the same date and title"
        elif rival and c - rival < 15:
            c = max(5, min(c, 50 + 2 * (c - rival)))
            why += ", but another match is nearly as good" if rival < c or c > 50 else ", but another match is equally good"
        used_f.add(i)
        used_n.add(j)
        rows.append(dict(confidence=c, file=files[i]["name"], slug=notes[j]["slug"], title=notes[j]["title"],
                         speaker=notes[j]["speaker"], note_date=str(notes[j]["date"] or ""), reason=why))
    rows.sort(key=lambda r: (-r["confidence"], r["note_date"]))
    return rows, [f for i, f in enumerate(files) if i not in used_f], [n for j, n in enumerate(notes) if j not in used_n]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--folder", type=Path)
    src.add_argument("--names", type=Path)
    ap.add_argument("--csv", type=Path)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--min", type=int, default=90)
    a = ap.parse_args()
    if a.folder:
        if not a.folder.is_dir():
            sys.exit(f"Folder not found: {a.folder}")
        paths = [p.relative_to(a.folder).as_posix() for p in sorted(a.folder.rglob("*")) if p.is_file()]
    else:
        paths = [x.split("\t")[0].strip() for x in a.names.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    files = [dict(name=p, stem=clean(p)) for p in paths if Path(p).suffix.lower() in AUDIO]
    rows, extra, missing = match(files, load_notes())
    for r in rows:
        print(f"{r['confidence']:3}%  {r['file']}  ->  {r['note_date'] or 'undated'} {r['title']} ({r['speaker']})\n      {r['reason']}")
    print(f"\n{len(rows)} matched, {len(extra)} recordings without a message, {len(missing)} messages without a recording")
    for f in extra:
        print("  recording left over:", f["name"])
    for n in missing:
        print("  no recording:", n["date"] or "undated", n["title"])
    if a.csv:
        with a.csv.open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, ["confidence", "file", "slug", "title", "speaker", "note_date", "reason"])
            w.writeheader()
            w.writerows(rows)
    if a.write:
        keep = {r["slug"]: r["file"] for r in rows if r["confidence"] >= a.min}
        (ROOT / "audio.json").write_text(json.dumps(dict(base="", files=dict(sorted(keep.items()))), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {len(keep)} matches to audio.json")


if __name__ == "__main__":
    main()
