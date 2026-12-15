"""Fill ISBNs, page counts and covers from Nasser's copy of aseeralkotb.com's book data.

Nasser supplied the file (15 Dec 2026): `aseeralkotb110000.json` in the repo folder,
gitignored, one API response per line (about 70,000 books). It is read here, on this
Mac, and never committed. A record counts only for the book's **own edition**: same
title (brackets and spelling normalized) and same publisher (`same_publisher`). Their
author names are mostly in Latin letters, so they cannot be compared with ours.

Writes `data/enrichment/aseeralkotb.json` in the format the build reads
({key: edition_key, match: {id, isbn, pages, year, cover}}). Only books left with no
cover get one: it is downloaded once, one request a second, into `site/covers/`
and served from the site itself, so visitors never load aseeralkotb's servers.
Descriptions, prices and ratings are not kept: descriptions are publishers' copyrighted
text, and prices and ratings are not published. `--prices` prints a private spending
estimate instead.

    .venv/bin/python scripts/aseeralkotb.py            # match, write the cache, fetch covers
    .venv/bin/python scripts/aseeralkotb.py --prices   # also print the price estimate
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data as bd  # noqa: E402

SCRAPE = bd.ROOT / "aseeralkotb110000.json"
INDEX = bd.ENRICHMENT_DIR / "aseeralkotb" / "index.json"
CACHE = bd.ENRICHMENT_DIR / "aseeralkotb.json"
COVER_DIR = bd.SITE_DIR / "covers"
CDN = "https://cdn.aseeralkotb.com/"
USER_AGENT = "library-catalogue-lookup/0.3 (personal home-library catalogue; low volume)"


def build_index() -> list[dict]:
    """The facts kept from each API response; descriptions are dropped here."""
    recs = []
    with open(SCRAPE, encoding="utf-8") as f:
        for line in f:
            if not line.startswith('{"data"'):
                continue
            d = json.loads(line)["data"]
            a, r = d.get("attributes", {}), d.get("relationships", {})
            pubs = r.get("publisher") or []
            pubs = [pubs] if isinstance(pubs, dict) else pubs
            recs.append({"id": d.get("id"), "title": a.get("title"), "isbn": a.get("isbn"),
                         "pages": a.get("page_count"), "year": a.get("publication_year"), "poster": a.get("poster"),
                         "price": a.get("price"), "currency": (a.get("currency") or {}).get("code"),
                         "publishers": [p.get("attributes", {}).get("name") for p in pubs if isinstance(p, dict)]})
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
    return recs


def title_key(title: str) -> str:
    return " ".join(bd.normalize(bd._BRACKETS.sub("", str(title))).split())


def books_to_match(xlsx: Path):
    import openpyxl

    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    try:
        report = bd.Report()
        rows = [b for b in bd.read_catalogue(wb, report) if b.shelf != bd.UNCONFIRMED]
        wishes = bd.read_wishlist(wb, report)
    finally:
        wb.close()
    return rows, wishes


SET_WORDS = ("جزء", "جزئين", "جزءين", "أجزاء", "اجزاء", "مجلد", "مجلدات", "series", "set", "box")
LATIN = re.compile("[A-Za-z]")
ENGLISH_ISBN = ("9780", "9781", "979")


def valid_isbn(isbn: str) -> bool:
    """The check digit adds up (many listings carry made-up numbers)."""
    if len(isbn) == 13 and isbn.isdigit():
        return sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(isbn)) % 10 == 0
    if len(isbn) == 10 and isbn[:9].isdigit() and (isbn[9].isdigit() or isbn[9] in "Xx"):
        total = sum((10 - i) * int(d) for i, d in enumerate(isbn[:9])) + (10 if isbn[9] in "Xx" else int(isbn[9]))
        return total % 11 == 0
    return False


def is_set(ours: str, theirs: str) -> bool:
    """Their listing names a set or series in brackets that our title does not."""
    extra = " ".join(bd._BRACKETS.findall(theirs)).lower()
    return any(w in extra for w in SET_WORDS) and not any(w in ours.lower() for w in SET_WORDS)


def best(records: list[dict]) -> dict:
    """Of several listings of the same edition: one with an ISBN, then the latest."""
    return max(records, key=lambda r: (bool(r.get("isbn")), bool(r.get("pages")), str(r.get("year") or "")))


def has_cover(key: str, work: str, enrichment: dict) -> bool:
    """Whether another source already gives this book a cover (otherCover does not count)."""
    nwf = enrichment.get("neelwafurat", {}).get(key) or {}
    own = enrichment.get("oleditions", {}).get(key) or {}
    ol = enrichment.get("openlibrary", {}).get(work) or {}
    return bool(nwf.get("cover") or own.get("cover") or ol.get("cover"))


def fetch_cover(poster: str, record_id: str) -> str | None:
    if not str(poster).startswith(CDN):
        return None
    name = f"asr-{record_id}{Path(poster).suffix or '.webp'}"
    path = COVER_DIR / name
    if not path.exists():
        req = urllib.request.Request(urllib.parse.quote(poster, safe=":/%"), headers={"User-Agent": USER_AGENT})
        data = urllib.request.urlopen(req, timeout=30).read()
        if len(data) < 500 or len(data) > 300_000:
            return None
        COVER_DIR.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        time.sleep(1.0)
    return f"covers/{name}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--xlsx", type=Path, default=bd.DEFAULT_XLSX)
    parser.add_argument("--no-covers", action="store_true", help="do not download covers")
    parser.add_argument("--prices", action="store_true", help="print a private spending estimate")
    args = parser.parse_args(argv)

    recs = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() and "price" in INDEX.read_text(
        encoding="utf-8")[:2000] else build_index()
    by_title = defaultdict(list)
    for r in recs:
        if r.get("title"):
            by_title[title_key(r["title"])].append(r)

    rows, wishes = books_to_match(args.xlsx)
    enrichment = bd.read_enrichment()
    cache, prices, fetched = {}, {}, 0
    for title, author, publisher in [(b.title, b.author, b.publisher) for b in rows] + \
                                    [(w.title, w.author, w.publisher) for w in wishes]:
        if not publisher:
            continue
        key = bd.edition_key(title, author, publisher)
        if key in cache:
            continue
        same = [r for r in by_title.get(title_key(title), [])
                if any(p and bd.same_publisher(publisher, p) for p in r["publishers"])]
        if not same:
            continue
        r = best(same)
        match = {"id": r["id"]}
        # A set's ISBN and page count describe the set, not this volume.
        whole = not is_set(title, r["title"])
        isbn = str(r.get("isbn") or "").replace("-", "").strip()
        english_ok = not LATIN.search(str(title)) or isbn.startswith(ENGLISH_ISBN)
        if whole and english_ok and valid_isbn(isbn):
            match["isbn"] = isbn
        if whole and str(r.get("pages") or "").isdigit() and 0 < int(r["pages"]) < 5000:
            match["pages"] = int(r["pages"])
        if str(r.get("year") or "").isdigit():
            match["year"] = int(r["year"])
        if not args.no_covers and r.get("poster") and not has_cover(key, bd.lookup_key(title, author), enrichment):
            try:
                local = fetch_cover(r["poster"], r["id"])
                if local:
                    match["cover"] = local
                    fetched += 1
            except Exception as e:  # keep going; the next run tries again
                print(f"  cover for {title!r} failed: {e}", flush=True)
        cache[key] = {"key": key, "title": title, "author": author, "publisher": publisher,
                      "checked": "2026-12-15", "match": match}
        if r.get("price") and r.get("currency"):
            prices[key] = (float(r["price"]), r["currency"])

    CACHE.write_text("[\n" + ",\n".join(json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                                       for _, v in sorted(cache.items())) + "\n]\n", encoding="utf-8")
    print(f"{len(cache)} editions matched: {sum('isbn' in v['match'] for v in cache.values())} with an ISBN, "
          f"{sum('pages' in v['match'] for v in cache.values())} with a page count, "
          f"{sum('cover' in v['match'] for v in cache.values())} with a downloaded cover ({fetched} this run).")
    if args.prices:
        report_prices(rows, wishes, prices)
    return 0


def report_prices(rows, wishes, prices) -> None:
    """A private estimate, printed here and never written to the site."""
    def total(items):
        found = [prices[k] for k in items if k in prices]
        by_cur = defaultdict(float)
        for amount, cur in found:
            by_cur[cur] += amount
        return len(found), dict(by_cur)

    owned = [bd.edition_key(b.title, b.author, b.publisher) for b in rows if b.publisher]
    wanted = [bd.edition_key(w.title, w.author, w.publisher) for w in wishes
              if w.publisher and not w.bought]
    n, t = total(owned)
    print(f"Library: {n} of {len(rows)} books priced at aseeralkotb, total {t}")
    n, t = total(wanted)
    print(f"Wishlist still to buy: {n} of {sum(not w.bought for w in wishes)} priced, total {t}")


if __name__ == "__main__":
    sys.exit(main())
