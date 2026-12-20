#!/usr/bin/env python3
"""Check the ISBNs Nasser scans on the site's shelf scan (#/isbn) before they go into
the Sheet's ISBN column (J).

He scans his books' barcodes shelf by shelf on his phone and sends the result: a
tab-separated text that starts with "library-isbn-scans 1". This script:

  - finds each scan's catalogue row, by the site's book id (published_books() in
    build_data.py), else by title and shelf;
  - checks the ISBN (check digit, 978/979);
  - looks the ISBN up in the local sources (aseeralkotb's index, the Neel wa Furat
    and Open Library caches, the Goodreads ISBN list) and compares the title found
    there with the row's title, to catch a scan that went to the wrong book;
  - sorts the scans into "write" (confirmed, or unknown to every source), "hold"
    (a source names another title, the same ISBN went to two titles, no row found)
    and "nothing to do" (no barcode, or the Sheet already has it).

Run on this Mac:

    .venv/bin/python scripts/isbn_scans.py scans.tsv [--xlsx data/library.xlsx] [--plan plan.json]

The plan lists the Sheet rows and ISBNs to write; Claude writes them into column J
with the Sheet connector, then the Sheet is exported and the site rebuilt as usual.
It reads only local files and sends nothing anywhere.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data as bd  # noqa: E402

FORMAT = "library-isbn-scans 1"
ENRICHMENT = bd.ENRICHMENT_DIR


@dataclass
class Scan:
    line: int
    id: str
    shelf: str
    pos: str
    isbn: str
    status: str
    title: str
    author: str


@dataclass
class Verdict:
    scan: Scan
    action: str                      # write, hold, none
    reason: str
    row: int | None = None
    sheet_title: str = ""
    sheet_isbn: str = ""
    shown: str = ""                  # the ISBN the site showed (column J or a looked-up one)
    sources: list = field(default_factory=list)


def parse(text: str) -> list[Scan]:
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(FORMAT)), None)
    if start is None:
        raise SystemExit(f"Not a shelf scan export: the first line should start with {FORMAT!r}.")
    scans = []
    for n, line in enumerate(lines[start + 1:], start + 2):
        if not line.strip() or line.startswith("id\t"):
            continue
        parts = line.split("\t")
        if len(parts) < 7:
            parts += [""] * (7 - len(parts))
        scans.append(Scan(n, *[p.strip() for p in parts[:7]]))
    return scans


def words(title: str) -> set[str]:
    clean = bd._BRACKETS.sub("", str(title or "")).split(" / ")[0]
    return {w for w in re.sub(r"[^\w\s]", " ", bd.normalize(clean)).split() if len(w) > 1}


def titles_agree(ours: str, theirs: str) -> bool:
    """Most of the shorter title's words are in the other (subtitles and series
    names come and go between listings)."""
    a, b = words(ours), words(theirs)
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.6


def isbn13(value) -> str:
    """The ISBN-13 form of a valid ISBN, or ''."""
    code = re.sub(r"[\s-]", "", str(value or "")).upper()
    if len(code) == 10 and bd.valid_isbn(code):
        body = "978" + code[:9]
        check = (10 - sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(body)) % 10) % 10
        return body + str(check)
    return code if len(code) == 13 and bd.valid_isbn(code) else ""


def load_sources() -> dict[str, list[tuple[str, str, str]]]:
    """ISBN-13 -> [(title, publisher, source)] from the local lookup files."""
    found: dict[str, list] = defaultdict(list)

    def add(isbn, title, publisher, source):
        key = isbn13(isbn)
        if key and title:
            found[key].append((str(title), str(publisher or ""), source))

    def read(name):
        path = ENRICHMENT / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []

    for rec in read("aseeralkotb/index.json"):
        add(rec.get("isbn"), rec.get("title"), ", ".join(p for p in rec.get("publishers") or [] if p), "aseeralkotb")
    for name in ("neelwafurat.json", "neelwafurat-manual.json"):
        for rec in read(name):
            m = rec.get("match") or {}
            add(m.get("isbn"), m.get("fullTitle") or m.get("title"), m.get("publisher"), "Neel wa Furat")
    for rec in read("oleditions.json"):
        m = rec.get("match") or {}
        add(m.get("isbn"), m.get("title"), m.get("publisher"), "Open Library")
    isbns = read("isbns.json")
    for rec in isbns if isinstance(isbns, list) else []:
        for isbn in rec.get("isbns") or []:
            add(isbn, rec.get("title"), "", "Goodreads (local ISBN list)")
    return found


def check(scans: list[Scan], rows: list, sources: dict, shown: dict | None = None) -> list[Verdict]:
    """`shown`: book id -> the ISBN the site showed for it, to say what a scan replaces."""
    published = bd.published_books(rows)
    by_id = {book_id: b for b, book_id in published}
    by_title_shelf = defaultdict(list)
    for b, _ in published:
        by_title_shelf[(bd.normalize(b.title), b.shelf)].append(b)
    shelf_code = {"desk": bd.OFF_SHELF}
    sheet_owner = defaultdict(list)  # ISBN already in column J -> rows
    for b in rows:
        if isbn13(b.isbn):
            sheet_owner[isbn13(b.isbn)].append(b)

    # The same ISBN scanned for books with different titles: hold them all.
    titles_per_isbn = defaultdict(set)
    for s in scans:
        if s.isbn:
            titles_per_isbn[isbn13(s.isbn) or s.isbn].add(" ".join(sorted(words(s.title))))

    out = []
    for s in scans:
        book = by_id.get(s.id)
        if book is None:
            candidates = by_title_shelf.get((bd.normalize(s.title), shelf_code.get(s.shelf, s.shelf)), [])
            book = candidates[0] if len(candidates) == 1 else None
        v = Verdict(s, "hold", "", row=book.row if book else None,
                    sheet_title=book.title if book else "", sheet_isbn=book.isbn if book else "",
                    shown=(shown or {}).get(s.id, ""))
        out.append(v)
        if not s.isbn:
            v.action, v.reason = "none", "no barcode"
            continue
        if book is None:
            v.reason = "no catalogue row with this id, or with this title on this shelf"
            continue
        code = isbn13(s.isbn)
        if not code or not code.startswith(("978", "979")):
            v.reason = f"{s.isbn} is not a valid ISBN"
            continue
        v.sources = sources.get(code, [])
        if len(titles_per_isbn[code]) > 1:
            v.reason = "the same ISBN was scanned for books with different titles"
            continue
        others = [b for b in sheet_owner.get(code, []) if b.row != book.row and not titles_agree(b.title, book.title)]
        if others:
            v.reason = f"column J already gives this ISBN to row {others[0].row}, «{others[0].title}»"
            continue
        if isbn13(book.isbn) == code:
            v.action, v.reason = "none", "already in column J"
            continue
        if v.sources:
            if any(titles_agree(book.title, title) for title, _, _ in v.sources):
                v.action, v.reason = "write", "a source lists this ISBN under the same title"
            else:
                v.reason = "a source lists this ISBN under another title"
            continue
        v.action, v.reason = "write", "no source knows this ISBN (scanned from the book in hand)"
    return out


def report(verdicts: list[Verdict]) -> str:
    lines = []
    groups = [("write", "Write to column J"), ("hold", "Hold for a look"), ("none", "Nothing to do")]
    for action, heading in groups:
        chosen = [v for v in verdicts if v.action == action]
        lines.append(f"\n{heading}: {len(chosen)}")
        reasons = defaultdict(list)
        for v in chosen:
            reasons[v.reason].append(v)
        for reason, items in sorted(reasons.items(), key=lambda kv: -len(kv[1])):
            lines.append(f"  {reason}: {len(items)}")
            if action == "none":
                continue
            for v in items:
                was = (f" (column J had {v.sheet_isbn})" if v.sheet_isbn
                       else f" (the site showed {v.shown}, looked up)" if v.shown and isbn13(v.shown) != isbn13(v.scan.isbn)
                       else "")
                seen = "; ".join(f"{src}: «{title}»" + (f", {pub}" if pub else "") for title, pub, src in v.sources[:2])
                lines.append(f"    row {v.row or '?'} · {v.scan.shelf} #{v.scan.pos} · «{v.scan.title}» · {v.scan.isbn}{was}"
                             + (f"\n      {seen}" if seen and action == "hold" else ""))
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scans", type=Path, help="the text the shelf scan page exported")
    parser.add_argument("--xlsx", type=Path, default=bd.ROOT / "data" / "library.xlsx")
    parser.add_argument("--plan", type=Path, help="write the rows and ISBNs to put in column J here (JSON)")
    args = parser.parse_args(argv)

    import openpyxl

    scans = parse(args.scans.read_text(encoding="utf-8"))
    wb = openpyxl.load_workbook(args.xlsx, read_only=True, data_only=True)
    try:
        rows = bd.read_catalogue(wb, bd.Report())
    finally:
        wb.close()
    books = json.loads((bd.SITE_DIR / "data" / "books.json").read_text(encoding="utf-8"))["books"]
    verdicts = check(scans, rows, load_sources(), {b["id"]: b.get("isbn", "") for b in books})
    print(f"{len(scans)} scans read.", report(verdicts))
    if args.plan:
        plan = [{"row": v.row, "isbn": isbn13(v.scan.isbn), "title": v.sheet_title, "was": v.sheet_isbn or v.shown,
                 "confirmed": bool(v.sources)} for v in verdicts if v.action == "write"]
        args.plan.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nPlan: {len(plan)} rows written to {args.plan}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
