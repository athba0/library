"""Find ISBNs for the catalogue's works in the two Goodreads datasets on this Mac.

The datasets (goodreads/: UCSD Book Graph, late 2017; goodreads2/: a 2020 Kaggle
copy of Goodreads) are never committed or published. UCSD's terms say "academic use
only" and "do not redistribute", and Goodreads' terms forbid publishing its listings,
so Nasser chose (14 Dec 2026) to use them here only to find ISBNs. enrich.py's Open
Library lookup tries those ISBNs when its title search finds nothing; the site then
shows Open Library's cover and rating, never anything from Goodreads.

Writes data/enrichment/isbns.json (gitignored):
[{"key": work key, "title": ..., "author": ..., "isbns": [most-rated edition first]}]

    .venv/bin/python -I scripts/goodreads_isbns.py
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_data as bd  # noqa: E402
import enrich  # noqa: E402

UCSD = ROOT / "goodreads"
KAGGLE = ROOT / "goodreads2"
OUT = ROOT / "data" / "enrichment" / "isbns.json"
MAX_ISBNS = 6  # per work; Open Library is asked about them in turn


def clean_isbn(value: str | None) -> str | None:
    """An ISBN-10 or ISBN-13 with its hyphens removed, or None."""
    digits = re.sub(r"[^0-9Xx]", "", value or "").upper()
    if len(digits) == 13 and digits.isdigit() or len(digits) == 10 and digits[:9].isdigit():
        return digits
    return None


def catalogue_index(books: list[tuple[str, bd.Book]]) -> dict[str, list]:
    """Cleaned title (each half of a bilingual one) -> works with that title. Books
    with no author are left out: a bare title matches too many other books."""
    index: dict[str, list] = {}
    for key, b in books:
        if not b.author.strip():
            continue
        for t in [b.title] + b.title.split(" / ")[1:]:
            ct = enrich.clean_title(t)
            if ct:
                index.setdefault(ct, []).append((key, b, t, enrich.in_series(b.title, b.author)))
    return index


def editions(wanted: set[str]) -> iter:
    """(title, author names, ISBNs, ratings count) for each edition in both datasets
    whose cleaned title is in `wanted`."""
    authors = {}
    with open(UCSD / "goodreads_book_authors.json", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            authors[d["author_id"]] = d["name"]
    marker = '"title_without_series": "'  # the last field: read it before parsing the line
    with open(UCSD / "goodreads_books.json", encoding="utf-8") as f:
        for line in f:
            i = line.rfind(marker)
            try:
                if i < 0 or enrich.clean_title(json.loads('"' + line[i + len(marker):].rstrip()[:-2] + '"')) not in wanted:
                    continue
            except ValueError:
                pass  # parse the whole line instead
            d = json.loads(line)
            yield (d.get("title_without_series") or "", [authors.get(a["author_id"], "") for a in d.get("authors", [])],
                   [d.get("isbn13"), d.get("isbn")], int(d.get("ratings_count") or 0))
    csv.field_size_limit(10 ** 9)
    for path in sorted(KAGGLE.glob("book*.csv")):
        with open(path, encoding="utf-8", newline="") as f:
            for d in csv.DictReader(f):
                if enrich.clean_title(d.get("Name") or "") not in wanted:
                    continue
                total = (d.get("RatingDistTotal") or "").split(":")[-1]
                yield d.get("Name") or "", [d.get("Authors") or ""], [d.get("ISBN")], int(total) if total.isdigit() else 0


def main() -> int:
    xlsx = ROOT / "data" / "library.xlsx"
    books = enrich.catalogue_books(xlsx, lambda b: bd.lookup_key(b.title, b.author))
    index = catalogue_index(books)
    found: dict[str, dict] = {}
    for title, names, isbns, ratings in editions(set(index)):
        for key, b, ours, series in index.get(enrich.clean_title(title), []):
            if enrich.title_matches(ours, title, series) and enrich.author_matches(b.author, names):
                entry = found.setdefault(key, {"title": b.title, "author": b.author, "editions": {}})
                for isbn in filter(None, map(clean_isbn, isbns)):
                    entry["editions"][isbn] = max(ratings, entry["editions"].get(isbn, 0))
    out = []
    for key, e in sorted(found.items()):
        ranked = sorted(e["editions"], key=lambda i: -e["editions"][i])[:MAX_ISBNS]
        if ranked:
            out.append({"key": key, "title": e["title"], "author": e["author"], "isbns": ranked})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("[\n" + ",\n".join(json.dumps(e, ensure_ascii=False) for e in out) + "\n]\n", encoding="utf-8")
    print(f"{len(found)} of {len(books)} works found in the Goodreads datasets, {len(out)} with an ISBN. "
          f"Wrote {OUT.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
