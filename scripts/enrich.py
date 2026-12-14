#!/usr/bin/env python3
"""Look up extra details for the catalogue's books and cache them in data/enrichment/.

    python3 scripts/enrich.py openlibrary   # rating, pages, cover from Open Library
    python3 scripts/enrich.py neelwafurat   # price, ISBN, pages, cover, link from Neel wa Furat

Each source keeps its own cache file (data/enrichment/<source>.json), so a run
can be stopped and resumed and never repeats a lookup. Open Library is looked up
once per work, Neel wa Furat once per edition (work plus publisher). Pass
--refresh to look everything up again, or --limit N to try a few.
scripts/build_data.py reads the caches and adds the matched details to the site.

Lookups are slow on purpose: one request at a time, with a pause between them.
Nothing about the owner is sent: only book titles and author surnames.
Publishers' descriptions are not collected: they are copyrighted, and the site
links to the store's page instead.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data as bd  # noqa: E402

ROOT = bd.ROOT
CACHE_DIR = bd.ENRICHMENT_DIR
USER_AGENT = "library-catalogue-lookup/0.3 (personal home-library catalogue; low volume)"


# --- Matching -----------------------------------------------------------------

def clean_title(title: str, whole: bool = False) -> str:
    """Normalized title without brackets or the bilingual half, and without what
    follows a colon unless `whole`."""
    title = bd._BRACKETS.sub("", title).split(" / ")[0]
    if not whole:
        title = title.split(":")[0]
    return " ".join(re.sub(r"[-–—_.,،؛;:!?؟\"'«»]", " ", bd.normalize(title)).split())


# A store title with one of these, when ours has none, is a boxed set or omnibus.
_SET_WORDS = ("ثلاثيه", "رباعيه", "خماسيه", "مجموعه", "اعمال كامله", "set", "collection", "trilogy", "boxed")
SERIES: set[str] = set()  # filled by main(), see find_series()


def names_a_set(title: str) -> bool:
    text = f" {clean_title(title, whole=True)} "
    return any(f" {w} " in text for w in _SET_WORDS)


def series_key(title: str, author: str) -> str:
    return clean_title(title) + "|" + ",".join(sorted(bd.surnames(author)))


def find_series(books: list[bd.Book]) -> set[str]:
    """Titles whose volumes are named after a colon: «مدن الملح: التيه», «مدن الملح:
    الأخدود». For these the part after the colon must match too, or the volume
    would match the store's set or another volume."""
    parts: dict[str, set[str]] = {}
    for b in books:
        if ":" in b.title:
            parts.setdefault(series_key(b.title, b.author), set()).add(clean_title(b.title.split(":", 1)[1]))
    return {k for k, v in parts.items() if len(v) > 1}


def in_series(title: str, author: str) -> bool:
    return ":" in title and series_key(title, author) in SERIES


def skeleton(word: str) -> str:
    return bd._LONG_VOWELS.sub("", word) or word


def name_parts(names: list[str]) -> list[list[str]]:
    """Each person's normalized name words. A comma, or a switch between Arabic and
    Latin letters («طه حسين Taha Hussein»), starts another name. Titles such as د.
    and a word the store cut off («Fitzgerald, Fr...») are dropped."""
    people = []
    for name in names:
        name = re.sub(r"\([^)]*\)", " ", name or "").strip()
        if name.endswith("..."):
            name = name[:-3]
            name = name.rstrip(",، ") if name[-1:] in ",، " else name.rsplit(None, 1)[0] if " " in name else ""
        for part in re.split("[،,]", name):
            run, latin = [], None
            for word in bd.normalize(part).split():
                if "." in word:
                    continue
                is_latin = bool(re.match("[a-z]", word))
                if run and is_latin != latin:
                    people.append(run)
                    run = []
                run.append(word)
                latin = is_latin
            if run:
                people.append(run)
    return people


def titles_agree(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return f" {short} " in f" {long_} " and len(short) / len(long_) >= 0.6


def title_matches(ours: str, theirs: str, series: bool = False) -> bool:
    """Equal titles, or one inside the other covering 60% of it. When only one side has a
    subtitle after a colon, the parts before it must be equal. In a `series` (see
    find_series) the part after the colon must match as well."""
    if names_a_set(theirs) and not names_a_set(ours):
        return False
    if series and ":" in ours:
        # Both the work's name and the volume's, in a title not much longer than ours:
        # «أسفار مدينة الطين 2: سفر التبة» for «أسفار مدينة الطين: سِفر التبّة».
        whole, theirs_ = clean_title(ours, whole=True), clean_title(theirs, whole=True)
        parts = (clean_title(ours), clean_title(ours.split(":", 1)[1]))
        return all(f" {p} " in f" {theirs_} " for p in parts) and len(whole) / max(len(theirs_), 1) >= 0.6
    if titles_agree(clean_title(ours, whole=True), clean_title(theirs, whole=True)):
        return True
    if series or (":" in ours) == (":" in theirs):
        return False
    return clean_title(ours) == clean_title(theirs)


def truncated_title_matches(ours: str, theirs: str, series: bool = False) -> bool:
    """A store shortens long titles to «…الجزء الراب...». Compare what is visible."""
    if not theirs.rstrip().endswith("..."):
        return title_matches(ours, theirs, series)
    cut = theirs.rstrip()[:-3]
    if names_a_set(cut) and not names_a_set(ours):
        return False
    for whole in (True,) if series else (True, False):
        stem, full = clean_title(cut, whole), clean_title(ours, whole)
        if series and len(stem) <= len(clean_title(ours)):
            continue  # the cut comes before the volume's name: «مدن الملح...»
        if len(stem) >= 6 and (full.startswith(stem) or (stem.startswith(full + " ") and len(full) >= 0.8 * len(stem))):
            return True
    return False


def author_matches(our_author: str, their_names: list[str]) -> bool:
    """Same author if the surnames agree once long vowels are dropped (راسل / رسل), or
    if one of our authors' first and last names both appear as written, in any order
    («Dickens Charles»). Comparing a surname with any of the other names would let
    مصطفى محمود match محمد جلال, or العقاد's «عباس محمود»."""
    ours = name_parts([our_author])
    if not ours:
        return True
    theirs = name_parts(their_names)
    if {skeleton(p[-1]) for p in ours} & {skeleton(p[-1]) for p in theirs}:
        return True
    their_words = {w for p in theirs for w in p}
    return any(p[0] in their_words and p[-1] in their_words for p in ours)


# --- HTTP ---------------------------------------------------------------------

def get_text(url: str, params: dict, accept: str = "text/html", timeout: int = 30) -> str:
    full = url + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, "Accept": accept})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                wait = int(e.headers.get("Retry-After") or 0) or 10 * (attempt + 1)
                print(f"    HTTP {e.code}, waiting {wait}s", flush=True)
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def get_json(url: str, params: dict) -> dict:
    return json.loads(get_text(url, params, accept="application/json"))


# --- Open Library ---------------------------------------------------------------

OL_SEARCH = "https://openlibrary.org/search.json"
OL_FIELDS = "key,title,author_name,number_of_pages_median,cover_i,ratings_average,ratings_count,language"


def openlibrary_lookup(book: bd.Book) -> dict:
    """Best matching work on Open Library, or {"match": None}."""
    title, author = book.title, book.author
    query_title = bd._BRACKETS.sub("", title).split(" / ")[0].strip()
    attempts = [{"title": query_title, "author": author}] if author else []
    attempts.append({"title": query_title})
    for params in attempts:
        data = get_json(OL_SEARCH, {**params, "fields": OL_FIELDS, "limit": 10})
        for doc in data.get("docs", []):
            if (title_matches(title, doc.get("title", ""), in_series(title, author))
                    and author_matches(author, doc.get("author_name") or [])):
                return {
                    "match": {
                        "work": doc.get("key"),
                        "title": doc.get("title"),
                        "authors": doc.get("author_name") or [],
                        "pages": doc.get("number_of_pages_median"),
                        "cover": doc.get("cover_i"),
                        "rating": round(doc["ratings_average"], 2) if doc.get("ratings_average") else None,
                        "ratings": doc.get("ratings_count") or 0,
                    }
                }
        time.sleep(1)
    return {"match": None}


# --- Neel wa Furat (neelwafurat.com) ---------------------------------------------
# No robots.txt and no rule against automated access in its policy page, checked
# 13 Dec 2026. One request at a time, NWF_PAUSE seconds apart.

NWF = "https://www.neelwafurat.com"
NWF_PAUSE = 1.5
_CARD_ID = re.compile(r"itempage\.aspx\?id=([\w-]+)")
_CARD_TITLE = re.compile(r"class='book-main'[^>]*>\s*<b[^>]*>\s*<a[^>]*>(.*?)</a>", re.S)
_CARD_LOCATE = re.compile(r"<div class='author-locate'>(.*?)</div>", re.S)
_CARD_PRICE = re.compile(r"class='ourprice'[^>]*>\s*([\d.,]+)\s*([A-Z]{3})")
_CARD_COVER = re.compile(r"<img src='(https://www\.neelwafurat\.com/images/[^']+)'")


def text_of(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def nwf_cards(page: str) -> list[dict]:
    """The books on a Neel wa Furat search page."""
    cards = []
    for chunk in page.split("<div class='book-card")[1:]:
        found_id, title, locate = _CARD_ID.search(chunk), _CARD_TITLE.search(chunk), _CARD_LOCATE.search(chunk)
        if not (found_id and title and locate):
            continue
        parts = [part.strip() for part in text_of(locate.group(1)).split("|")] + ["", ""]
        price, cover = _CARD_PRICE.search(chunk), _CARD_COVER.search(chunk)
        cards.append({
            "id": found_id.group(1),
            "title": text_of(title.group(1)),
            "author": re.sub(r"^لـ\s*", "", parts[0]),
            "publisher": parts[1],
            "binding": parts[2],
            "price": float(price.group(1).replace(",", "")) if price else None,
            "currency": price.group(2) if price else None,
            "cover": cover.group(1) if cover and not re.search(r"nopic|no_?(?:image|cover)", cover.group(1), re.I) else None,
        })
    return cards


def nwf_item(item_id: str) -> dict:
    """Full title, ISBN and page count from a book's page."""
    page = get_text(NWF + "/itempage.aspx", {"id": item_id, "search": "books"})
    text = text_of(re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S).replace("<", " | <"))
    out = {}
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Book" and data.get("name"):
            out["fullTitle"] = text_of(data["name"])  # it may hold <t dir=…> markup
    isbn = re.search(r"(?:ردمك|ISBN)\s*:?\s*(?:\|\s*)+([0-9Xx-]{10,17})", text)
    pages = re.search(r"(?:عدد الصفحات|الصفحات|Pages)\s*:?\s*(?:\|\s*)+(\d{1,5})\b", text)
    if isbn:
        out["isbn"] = isbn.group(1).replace("-", "")
    if pages and int(pages.group(1)) > 0:
        out["pages"] = int(pages.group(1))
    return out


def first_surname(author: str) -> str:
    """The last word of the first author's name, as written (د. and other titles dropped)."""
    first = re.split("[،,]", author)[0]
    words = [w for w in first.split() if "." not in w]
    return words[-1] if words else ""


def publisher_query(publisher: str) -> str:
    """The publisher's distinctive words as written: «دار الشروق» -> «الشروق»."""
    return " ".join(w for w in publisher.split() if bd.normalize(w) not in bd._PUBLISHER_WORDS)


def neelwafurat_lookup(book: bd.Book) -> dict:
    """The same edition (same publisher) on Neel wa Furat, else another edition of the work."""
    title = bd._BRACKETS.sub("", book.title).split(" / ")[0].strip()
    surname = first_surname(book.author)
    queries = [f"{title} {surname}".strip()] + ([title] if surname else [])

    def search(query: str) -> list[dict]:
        page = get_text(NWF + "/locate.aspx", {"search": "books", "entry": query, "Mode": "0"})
        return [c for c in nwf_cards(page)
                if truncated_title_matches(book.title, c["title"], in_series(book.title, book.author))
                and author_matches(book.author, [c["author"]])]

    cards = []
    for n, query in enumerate(queries):
        if n:
            time.sleep(NWF_PAUSE)
        cards = search(query)
        if cards:
            break
    if not cards:
        return {"match": None}
    same = [c for c in cards if bd.same_publisher(book.publisher, c["publisher"])]
    publisher = publisher_query(book.publisher)
    if not same and publisher:
        # The first page lists the newest editions. The search also matches publisher
        # names, so ask once more for this book's own publisher.
        time.sleep(NWF_PAUSE)
        same = [c for c in search(f"{queries[0]} {publisher}") if bd.same_publisher(book.publisher, c["publisher"])]
    chosen = sorted(same, key=lambda c: c["price"] is None)[0] if same else cards[0]
    match = {**chosen, "edition": bool(same)}
    if same:
        time.sleep(NWF_PAUSE)
        match.update(nwf_item(chosen["id"]))
    return {"match": match}


# Each source: how a book is keyed in its cache, the lookup, and the pause after it.
SOURCES = {
    # source: (cache key, lookup, pause between books, does a cached match still pass the rules?)
    "openlibrary": (lambda b: bd.lookup_key(b.title, b.author), openlibrary_lookup, 1.0,
                    lambda e, m: title_matches(e["title"], m["title"], in_series(e["title"], e["author"]))
                    and author_matches(e["author"], m["authors"])),
    "neelwafurat": (lambda b: bd.edition_key(b.title, b.author, b.publisher), neelwafurat_lookup, NWF_PAUSE,
                    lambda e, m: truncated_title_matches(e["title"], m["title"], in_series(e["title"], e["author"]))
                    and author_matches(e["author"], [m["author"]])),
}


# --- Driver ---------------------------------------------------------------------

def catalogue_books(xlsx: Path, key) -> list[tuple[str, bd.Book]]:
    """(key, book) for the first book with each distinct key, in shelf order. Also
    fills SERIES, which the title rules need."""
    import openpyxl

    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    try:
        rows = bd.read_catalogue(wb, bd.Report())
    finally:
        wb.close()
    SERIES.clear()
    SERIES.update(find_series(rows))
    seen, books = set(), []
    for b in sorted(rows, key=bd.shelf_sort_key):
        k = key(b)
        if k not in seen:
            seen.add(k)
            books.append((k, b))
    return books


def save_cache(source: str, cache: dict) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / f"{source}.json"
    tmp = path.with_suffix(".tmp")
    lines = [json.dumps({"key": k, **v}, ensure_ascii=False, separators=(",", ":")) for k, v in sorted(cache.items())]
    tmp.write_text("[\n" + ",\n".join(lines) + "\n]\n", encoding="utf-8")
    tmp.replace(path)


def read_cache(source: str) -> dict:
    path = CACHE_DIR / f"{source}.json"
    if not path.exists():
        return {}
    return {entry.pop("key"): entry for entry in json.loads(path.read_text(encoding="utf-8"))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source", choices=sorted(SOURCES))
    parser.add_argument("--xlsx", type=Path, default=bd.DEFAULT_XLSX)
    parser.add_argument("--limit", type=int, help="look up at most N new works")
    parser.add_argument("--refresh", action="store_true", help="look up works that are already cached")
    args = parser.parse_args(argv)

    key, lookup, pause, still_matches = SOURCES[args.source]
    books = catalogue_books(args.xlsx, key)
    cache = read_cache(args.source)
    # Matching rules get stricter over time. A cached match that fails them now is
    # dropped, so the book is looked up again below.
    stale = [k for k, v in cache.items() if v.get("match") and not still_matches(v, v["match"])]
    for k in stale:
        print(f"  Cached match no longer passes, looking it up again: {cache[k]['title']!r}", flush=True)
        del cache[k]
    todo = [(k, b) for k, b in books if args.refresh or k not in cache]
    cached = len(books) - len(todo)
    if args.limit:
        todo = todo[: args.limit]
    print(f"{len(books)} distinct books, {cached} already cached, looking up {len(todo)}.", flush=True)

    found = 0
    for i, (k, book) in enumerate(todo, 1):
        try:
            result = lookup(book)
        except Exception as e:  # keep going; the book is retried on the next run
            print(f"  [{i}/{len(todo)}] {book.title!r}: failed ({e})", flush=True)
            continue
        cache[k] = {"title": book.title, "author": book.author, "publisher": book.publisher,
                    "checked": time.strftime("%Y-%m-%d"), **result}
        found += result["match"] is not None
        if i % 25 == 0 or i == len(todo):
            save_cache(args.source, cache)
            print(f"  [{i}/{len(todo)}] {found} matched so far", flush=True)
        time.sleep(pause)
    save_cache(args.source, cache)
    matched = sum(1 for v in cache.values() if v.get("match"))
    print(f"Done. {matched} of {len(cache)} cached books have a match.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
