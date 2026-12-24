#!/usr/bin/env python3
"""Look up extra details for the catalogue's books and cache them in data/enrichment/.

    python3 scripts/enrich.py openlibrary   # rating, pages, cover from Open Library
    python3 scripts/enrich.py neelwafurat   # price, ISBN, pages, cover, link from Neel wa Furat
    python3 scripts/enrich.py neelwafurat --archive   # the same, from Nasser's local copy of the store
    python3 scripts/enrich.py wikipedia     # a few lines from the book's Wikipedia article
    python3 scripts/enrich.py specs --wishlist   # page size and binding, for the weight estimate

Each source keeps its own cache file (data/enrichment/<source>.json), so a run
can be stopped and resumed and never repeats a lookup. Open Library is looked up
once per work, Neel wa Furat once per edition (work plus publisher). Pass
--refresh to look everything up again, or --limit N to try a few.
scripts/build_data.py reads the caches and adds the matched details to the site.

Lookups are slow on purpose: one request at a time, with a pause between them.
Nothing about the owner is sent: only book titles and author surnames.
Publishers' descriptions are not collected: they are copyrighted, and the site
links to the store's page instead. Wikipedia's text is CC BY-SA 4.0, so a short
excerpt is kept and the site credits the article and the licence.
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
    find_series) the part after the colon must match as well. The store writes a subtitle
    after «؛» as often as after a colon («دلشاد ؛ سيرة الجوع والشبع»), so «؛» counts as one."""
    ours, theirs = ours.replace("؛", ":"), theirs.replace("؛", ":")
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

def get_text(url: str, params: dict, accept: str = "text/html", timeout: int = 30,
             user_agent: str = USER_AGENT) -> str:
    full = url + "?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(full, headers={"User-Agent": user_agent, "Accept": accept})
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


def get_json(url: str, params: dict, user_agent: str = USER_AGENT) -> dict:
    return json.loads(get_text(url, params, accept="application/json", user_agent=user_agent))


# --- Open Library ---------------------------------------------------------------

OL_SEARCH = "https://openlibrary.org/search.json"
OL_EDITION = "https://openlibrary.org/isbn/{}.json"
OL_FIELDS = "key,title,author_name,number_of_pages_median,cover_i,ratings_average,ratings_count,language"
_ISBNS: dict[str, list[str]] | None = None


def isbns_for(book: bd.Book) -> list[str]:
    """ISBNs for the book's work from data/enrichment/isbns.json, which
    scripts/goodreads_isbns.py finds in the Goodreads datasets on this Mac. They are
    only used to ask Open Library; nothing from Goodreads is published."""
    global _ISBNS
    if _ISBNS is None:
        _ISBNS = {k: v.get("isbns", []) for k, v in read_cache("isbns").items()}
    return _ISBNS.get(bd.lookup_key(book.title, book.author), [])


def _ol_match(doc: dict, via: str = "title") -> dict:
    return {
        "work": doc.get("key"),
        "title": doc.get("title"),
        "authors": doc.get("author_name") or [],
        "pages": doc.get("number_of_pages_median"),
        "cover": doc.get("cover_i"),
        "rating": round(doc["ratings_average"], 2) if doc.get("ratings_average") else None,
        "ratings": doc.get("ratings_count") or 0,
        "via": via,
    }


def edition_cover(isbns: list[str], work: str | None) -> int | None:
    """A cover of one of these editions, if the edition belongs to `work`. Open Library
    shows one cover per work and leaves it empty when its chosen edition has none."""
    for isbn in isbns[:3]:
        time.sleep(1)
        try:
            edition = get_json(OL_EDITION.format(isbn), {})
        except urllib.error.HTTPError:
            continue
        if work and work in [w.get("key") for w in edition.get("works", [])]:
            cover = next((c for c in edition.get("covers", []) if isinstance(c, int) and c > 0), None)
            if cover:
                return cover
    return None


def openlibrary_lookup(book: bd.Book) -> dict:
    """Best matching work on Open Library, or {"match": None}. Searched by title and
    author, then by the work's ISBNs (see isbns_for)."""
    title, author = book.title, book.author
    isbns = isbns_for(book)
    query_title = bd._BRACKETS.sub("", title).split(" / ")[0].strip()
    attempts = [{"title": query_title, "author": author}] if author else []
    attempts.append({"title": query_title})
    for params in attempts:
        data = get_json(OL_SEARCH, {**params, "fields": OL_FIELDS, "limit": 10})
        for doc in data.get("docs", []):
            if (title_matches(title, doc.get("title", ""), in_series(title, author))
                    and author_matches(author, doc.get("author_name") or [])):
                match = _ol_match(doc)
                if not match["cover"] and isbns:
                    match["cover"] = edition_cover(isbns, doc.get("key"))
                return {"match": match}
        time.sleep(1)
    # The title search can miss a work an ISBN finds («One Summer: America 1927» is
    # «One Summer» there). Open Library files some editions under the wrong work (the
    # manga of «The Life-Changing Magic of Tidying Up» under the book), so the title
    # and author must agree here too.
    for isbn in isbns[:3]:
        data = get_json(OL_SEARCH, {"q": f"isbn:{isbn}", "fields": OL_FIELDS, "limit": 1})
        time.sleep(1)
        for doc in data.get("docs", []):
            if (title_matches(title, doc.get("title", ""), in_series(title, author))
                    and author_matches(author, doc.get("author_name") or [])):
                match = _ol_match(doc, via="isbn")
                if not match["cover"]:
                    match["cover"] = edition_cover([isbn], doc.get("key"))
                return {"match": match}
    return {"match": None}


OL_EDITION_FIELDS = ("key,title,author_name,editions,editions.key,editions.title,editions.publisher,"
                     "editions.isbn,editions.cover_i")


LATIN = re.compile("[A-Za-z]")
_LATIN_ISBN = ("9780", "9781", "979")  # English-language registration groups


def own_edition(book: bd.Book, publisher: str, isbn: str) -> bool:
    """Is an Open Library edition the book's own? Our publisher's words must all be in
    theirs («Penguin Readers» is not «Penguin Books»), it is no audiobook, and an
    English book's ISBN is registered in an English-language group (Open Library
    holds some foreign ISBNs under English editions)."""
    ours, theirs = bd.publisher_words(book.publisher), bd.publisher_words(publisher)
    if not ours or not ours <= theirs or "audio" in publisher.lower():
        return False
    return not (LATIN.search(book.title) and not isbn.startswith(_LATIN_ISBN))


def oleditions_lookup(book: bd.Book) -> dict:
    """The ISBN (and cover) of the book's own edition on Open Library: same work, and an
    edition whose publisher is the book's (bd.same_publisher). Used for books whose
    edition Neel wa Furat does not sell. Another publisher's edition is never taken."""
    title, author = book.title, book.author
    query_title = bd._BRACKETS.sub("", title).split(" / ")[0].strip().replace('"', "")
    publisher = publisher_query(book.publisher)
    if not publisher:
        return {"match": None}
    parts = [f'title:"{query_title}"', f"publisher:({publisher})"]
    surname = first_surname(author)
    if surname:
        parts.append(f"author:({surname})")
    data = get_json(OL_SEARCH, {"q": " ".join(parts), "fields": OL_EDITION_FIELDS, "limit": 5})
    for doc in data.get("docs", []):
        # The first named author must be ours: an adaptation (Odyr's graphic «Animal
        # Farm») lists the original author after its own.
        if not (title_matches(title, doc.get("title", ""), in_series(title, author))
                and author_matches(author, (doc.get("author_name") or [])[:1])):
            continue
        for ed in (doc.get("editions") or {}).get("docs", []):
            publishers = ed.get("publisher") or []
            ed_title = ed.get("title") or ""
            # The edition itself must be this book, not a volume that bundles it with others.
            if (not title_matches(title, ed_title, in_series(title, author))
                    or (" / " in ed_title and " / " not in title)):
                continue
            isbns = [i for i in ed.get("isbn") or [] if len(i) == 13] or ed.get("isbn") or []
            publisher = next((p for p in publishers if isbns and own_edition(book, p, isbns[0])), None)
            if publisher:
                return {"match": {"work": doc.get("key"), "edition": ed.get("key"), "title": doc.get("title"),
                                  "authors": doc.get("author_name") or [], "publisher": publisher,
                                  "isbn": isbns[0], "cover": ed.get("cover_i")}}
    return {"match": None}


# --- Wikipedia (via Wikidata) ---------------------------------------------------
# The book is found on Wikidata, which says what an item is and who wrote it, so a
# film, a person or another author's book of the same name is not taken. The excerpt
# comes from the article in the book's own language, or else the English one.

WD_API = "https://www.wikidata.org/w/api.php"
WIKI_API = "https://{}.wikipedia.org/w/api.php"
WIKI_SUMMARY = "https://{}.wikipedia.org/api/rest_v1/page/summary/{}"
WIKI_PAUSE = 0.5
# Wikimedia lets an anonymous script make 10 requests a minute, or 200 if its
# User-Agent gives a contact page (Wikimedia APIs/Rate_limits, checked 14 Dec 2026).
# Nasser agreed to name the public repository as the contact.
WIKI_USER_AGENT = (f"LibraryCatalogueBot/0.4 (https://github.com/athba0/library) "
                   f"python-urllib/{sys.version_info.major}.{sys.version_info.minor}")
EXCERPT_MAX = 400  # characters; whole sentences where possible
LIST_PAGES = ("قائمة ", "List of ", "Lists of ")  # a list of works is never about one book
# Items that share a book's title and author but are not the book.
NOT_BOOKS = {"Q5", "Q11424", "Q5398426", "Q24856", "Q7889", "Q482994", "Q7366", "Q134556",
             "Q506240", "Q21191270", "Q1259759", "Q202866", "Q4167410"}
# A book series (Q277759) or novel series (Q1667921) is the book only under its own
# name: its aliases may be the titles of the books in it (عبقرية عمر, عبقرية محمد are
# aliases of عبقريات العقاد الإسلامية).
SERIES_KINDS = {"Q277759", "Q1667921"}
_ARABIC = re.compile("[\u0600-\u06FF]")
_SENTENCE_END = re.compile(r"(?<=[.!?؟])\s+")


def wiki_get(url: str, params: dict) -> dict:
    """Read-only requests, one at a time. (maxlag is for bots that edit; it also
    refuses reads whenever Wikidata's query service lags, which is often.)"""
    data = get_json(url, {**params, "format": "json"}, user_agent=WIKI_USER_AGENT)
    if "error" in data:
        raise RuntimeError(data["error"].get("info", "Wikimedia API error"))
    return data


def excerpt(text: str) -> str:
    """The first sentences of `text`, at most EXCERPT_MAX characters."""
    text = bd.clean_excerpt(" ".join(text.split()))
    if len(text) <= EXCERPT_MAX:
        return text
    out = ""
    for sentence in _SENTENCE_END.split(text):
        if out and len(out) + 1 + len(sentence) > EXCERPT_MAX:
            break
        out = f"{out} {sentence}".strip()
    if len(out) > EXCERPT_MAX:
        out = out[:EXCERPT_MAX].rsplit(" ", 1)[0].rstrip("،,;؛:") + "…"
    return out


def _claim_ids(entity: dict, prop: str) -> list[str]:
    ids = []
    for claim in entity.get("claims", {}).get(prop, []):
        value = claim.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(value, dict) and value.get("id"):
            ids.append(value["id"])
    return ids


def _names(entity: dict) -> list[str]:
    names = [v["value"] for v in entity.get("labels", {}).values()]
    names += [a["value"] for values in entity.get("aliases", {}).values() for a in values]
    return names


def _entities(ids: list[str], props: str) -> dict:
    if not ids:
        return {}
    time.sleep(WIKI_PAUSE)
    return wiki_get(WD_API, {"action": "wbgetentities", "ids": "|".join(ids[:50]), "props": props,
                             "languages": "ar|en"}).get("entities", {})


def _wikidata_ids(title: str, lang: str) -> list[str]:
    """Wikidata items whose label or alias is like the title."""
    found = wiki_get(WD_API, {"action": "wbsearchentities", "search": title, "language": lang,
                              "uselang": lang, "type": "item", "limit": 10})
    return [hit["id"] for hit in found.get("search", [])]


def _article_ids(title: str, lang: str) -> list[str]:
    """The Wikidata items of the articles a Wikipedia full-text search finds."""
    pages = wiki_get(WIKI_API.format(lang), {"action": "query", "generator": "search", "gsrsearch": title,
                                             "gsrnamespace": 0, "gsrlimit": 5, "prop": "pageprops",
                                             "ppprop": "wikibase_item"})
    ranked = sorted(pages.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    return [p["pageprops"]["wikibase_item"] for p in ranked if p.get("pageprops", {}).get("wikibase_item")]


def wikipedia_lookup(book: bd.Book) -> dict:
    """A few lines from the Wikipedia article about this book, or {"match": None}."""
    if not book.author:
        return {"match": None}  # a title alone is too easy to get wrong
    title = bd._BRACKETS.sub("", book.title).split(" / ")[0].strip()
    lang = "ar" if _ARABIC.search(title) else "en"
    checked: set[str] = set()
    for search in (_wikidata_ids, _article_ids):
        ids = [i for i in search(title, lang) if i not in checked]
        checked.update(ids)
        match = _first_article(book, title, lang, ids)
        if match:
            return {"match": match}
        time.sleep(WIKI_PAUSE)
    return {"match": None}


def _first_article(book: bd.Book, title: str, lang: str, ids: list[str]) -> dict | None:
    """The first of `ids` that is this book (same title and author, not a film or a
    person) and has an article, with the excerpt."""
    series = in_series(book.title, book.author)
    items = _entities(ids, "labels|aliases|claims|sitelinks")
    candidates = []
    for qid in ids:
        item = items.get(qid, {})
        kinds = set(_claim_ids(item, "P31"))
        authors = _claim_ids(item, "P50")
        sites = item.get("sitelinks", {})
        if not authors or kinds & NOT_BOOKS or not (f"{lang}wiki" in sites or "enwiki" in sites):
            continue
        own = [v["value"] for v in item.get("labels", {}).values()] if kinds & SERIES_KINDS else _names(item)
        names = own + [re.sub(r"\s*\([^)]*\)$", "", v["title"]) for k, v in sites.items()
                       if k in (f"{lang}wiki", "enwiki")]
        label = next((n for n in names if title_matches(book.title, n, series)), None)
        if label:
            candidates.append((qid, item, authors, label))
    if not candidates:
        return None
    people = _entities(sorted({a for c in candidates for a in c[2]}), "labels|aliases")
    for qid, item, authors, label in candidates:
        names = [n for a in authors for n in _names(people.get(a, {}))]
        if not author_matches(book.author, names):
            continue
        sites = item["sitelinks"]
        wiki = lang if f"{lang}wiki" in sites else "en"
        page = sites[f"{wiki}wiki"]["title"]
        time.sleep(WIKI_PAUSE)
        summary = get_json(WIKI_SUMMARY.format(wiki, urllib.parse.quote(page.replace(" ", "_"), safe="")), {},
                           user_agent=WIKI_USER_AGENT)
        text = summary.get("extract") or ""
        if summary.get("type") != "standard" or len(text) < 40:
            continue
        # A sitelink may be a redirect to another page, such as a list of the
        # author's works (عالم بلا خرائط), whose excerpt is not about this book.
        if summary.get("titles", {}).get("normalized", summary.get("title")) != page:
            continue
        if page.startswith(LIST_PAGES):  # Wikidata sometimes links a book to one
            continue
        return {
            "qid": qid, "title": label, "authors": names, "lang": wiki, "page": summary.get("title") or page,
            "url": summary.get("content_urls", {}).get("desktop", {}).get("page")
                   or f"https://{wiki}.wikipedia.org/wiki/{urllib.parse.quote(page.replace(' ', '_'))}",
            "text": excerpt(text),
        }
    return None


# --- Neel wa Furat (neelwafurat.com) ---------------------------------------------
# No robots.txt and no rule against automated access in its policy page, checked
# 13 Dec 2026. One request at a time, NWF_PAUSE seconds apart.

NWF = "https://www.neelwafurat.com"
NWF_PAUSE = 1.5
MAX_PAGES_OPENED = 3  # per search: book pages read to see an author's name in full
_CARD_ID = re.compile(r"itempage\.aspx\?id=([\w-]+)")
_CARD_TITLE = re.compile(r"class='book-main'[^>]*>\s*<b[^>]*>\s*<a[^>]*>(.*?)</a>", re.S)
_CARD_LOCATE = re.compile(r"<div class='author-locate'>(.*?)</div>", re.S)
_CARD_PRICE = re.compile(r"class='ourprice'[^>]*>\s*([\d.,]+)\s*([A-Z]{3})")
_CARD_COVER = re.compile(r"<img src='(https://www\.neelwafurat\.com/images/[^']+)'")
_CARD_AVAIL = re.compile(r"<div class='row bavail'>(.*?)</div>", re.S)  # empty while in stock


def nwf_in_stock(availability: str) -> bool:
    """A result card's availability line is empty while the book is in stock. It reads
    «يتوفر في 48 ساعة» when the store can get it within two days, and «نافد» (sold out)
    when it cannot; the store then offers to try to find a copy."""
    return bd.store_status(availability) is None


# The store also sells e-books, audiobooks and discs under a book's own title («كتاب إلكتروني/epub»,
# «كتاب مسموع», «CD/Cassette»). The library and the wishlist are printed books, so such a listing is
# never linked, priced or used for an ISBN or a page count. Until 24 Dec 2026 the lookup took them,
# and 37 wishes and 32 books linked to one.
_NOT_PAPER = re.compile(r"إلكتروني|مسموع|epub|pdf|\bCD\b|cassette", re.I)


def on_paper(binding: str | None) -> bool:
    return not _NOT_PAPER.search(binding or "")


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
        price, cover, avail = _CARD_PRICE.search(chunk), _CARD_COVER.search(chunk), _CARD_AVAIL.search(chunk)
        cards.append({
            "id": found_id.group(1),
            "title": text_of(title.group(1)),
            "author": re.sub(r"^لـ\s*", "", parts[0]),
            "publisher": parts[1],
            "binding": parts[2],
            "price": float(price.group(1).replace(",", "")) if price else None,
            "currency": price.group(2) if price else None,
            "cover": cover.group(1) if cover and not re.search(r"nopic|no_?(?:image|cover)", cover.group(1), re.I) else None,
            "availability": re.sub(r"^توفر الكتاب\s*:\s*", "", text_of(avail.group(1)).replace("ـ", "")) if avail else "",
        })
    return cards


_ITEM_PAGES: dict[str, str] = {}
# The cache as it was before this run, so a refresh need not read a book page again
# for details it already has (see neelwafurat_lookup).
_PREVIOUS: dict[str, dict] = {}


def nwf_page(item_id: str) -> str:
    """A book's page, fetched once per lookup (see neelwafurat_lookup)."""
    if item_id not in _ITEM_PAGES:
        _ITEM_PAGES[item_id] = get_text(NWF + "/itempage.aspx", {"id": item_id, "search": "books"})
    return _ITEM_PAGES[item_id]


def nwf_book(page: str) -> dict:
    """The schema.org Book record on a book's page, or {}."""
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Book":
            return data
    return {}


def nwf_authors(page: str) -> str:
    """The full author names on a book's page («لـ غازي بن عبد الرحمن القصيبي»).
    Search results cut them off, often before the surname."""
    people = nwf_book(page).get("author") or []
    if isinstance(people, dict):
        people = [people]
    names = [re.sub(r"^لـ\s*", "", text_of(p.get("name") or "")) for p in people if isinstance(p, dict)]
    return "، ".join(n for n in names if n)


def nwf_item(item_id: str) -> dict:
    """Full title, ISBN and page count from a book's page."""
    page = nwf_page(item_id)
    text = text_of(re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S).replace("<", " | <"))
    out = {}
    data = nwf_book(page)
    if data.get("name"):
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

    _ITEM_PAGES.clear()
    series = in_series(book.title, book.author)

    def search(query: str) -> list[dict]:
        page = get_text(NWF + "/locate.aspx", {"search": "books", "entry": query, "Mode": "0"})
        found, opened = [], 0
        for c in nwf_cards(page):
            if not on_paper(c["binding"]) or not truncated_title_matches(book.title, c["title"], series):
                continue
            if (not author_matches(book.author, [c["author"]]) and c["author"].endswith("...")
                    and opened < MAX_PAGES_OPENED):
                # The result cut the author's name short: read it in full on the book's page.
                opened += 1
                time.sleep(NWF_PAUSE)
                c["author"] = nwf_authors(nwf_page(c["id"])) or c["author"]
            if author_matches(book.author, [c["author"]]):
                found.append(c)
        return found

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
    match = nwf_choose(cards, same)
    if same:
        chosen_id = match["id"]
        old = (_PREVIOUS.get(bd.edition_key(book.title, book.author, book.publisher)) or {}).get("match") or {}
        kept = {k: old[k] for k in ("fullTitle", "isbn", "pages") if k in old}
        if old.get("id") == chosen_id and kept:
            match.update(kept)
        else:
            time.sleep(NWF_PAUSE)
            match.update(nwf_item(chosen_id))
    return {"match": match}


def nwf_choose(cards: list[dict], same: list[dict]) -> dict:
    """The listing to link: the same edition (`same`) first, and among its listings one in
    stock; else any matching edition. Notes an edition in stock when the chosen one is not,
    and another edition's cover when the chosen one has none."""
    if same:
        chosen = sorted(same, key=lambda c: (not nwf_in_stock(c["availability"]), c["price"] is None,
                                             c["cover"] is None))[0]
    else:
        chosen = sorted(cards, key=lambda c: (not nwf_in_stock(c["availability"]), c["cover"] is None))[0]
    match = {**chosen, "edition": bool(same)}
    if not nwf_in_stock(chosen["availability"]):
        # Title and author matter more to Nasser than the edition (18 Dec 2026), so note
        # an edition of the same book that can be bought now.
        listed = {c["id"]: c for c in cards + same}
        stocked = sorted((c for c in listed.values() if nwf_in_stock(c["availability"]) and c["price"]),
                         key=lambda c: c["price"])
        if stocked:
            match["inStockElsewhere"] = {k: stocked[0][k] for k in ("id", "title", "publisher", "price", "currency")}
    if not chosen["cover"]:
        # Another edition's cover is better than none; build_data.py uses it last.
        other = next((c["cover"] for c in same + cards if c["cover"]), None)
        if other:
            match["otherCover"] = other
    return match


# --- Neel wa Furat from the local archive -----------------------------------------
# Nasser's copy of the whole store (neel/, 21 Dec 2026; not in the repo): one row per listing
# with the details a book page holds, plus the store's popularity rank («المرتبة»: 1 is its
# best seller). It answers in milliseconds, so `--archive` sends no request to the store.
# Its blurbs are publishers' and the store's text: never copied out of it.
ARCHIVE = ROOT / "neel" / "data" / "nwf.sqlite"
_ARCHIVE: dict = {}
_ARCHIVE_COLS = ("url", "title", "author", "publisher", "format", "price", "currency", "cover_url",
                 "availability", "isbn", "isbn_norm", "pages", "rank", "detail_fetched_at")


def archive_head(title: str) -> str:
    """An archive key: the normalized title before a colon or «؛»."""
    return " ".join(bd.normalize(re.split(r"\s*[:؛;]\s*", bd._BRACKETS.sub("", title or ""))[0]).split())


def archive_open(path: Path | None = None):
    """The archive, read-only, with an index of its titles (built once per run). With no
    path: the one already open, else the default."""
    path = path or _ARCHIVE.get("path") or ARCHIVE
    if _ARCHIVE.get("path") != path:
        import sqlite3

        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        index: dict[str, list[int]] = {}
        for rowid, title in con.execute("SELECT rowid, title FROM listings"):
            index.setdefault(archive_head(title), []).append(rowid)
        _ARCHIVE.clear()
        _ARCHIVE.update(path=path, con=con, index=index)
    return _ARCHIVE["con"], _ARCHIVE["index"]


def archive_availability(text: str | None) -> str:
    """The book page's wording, as a result card would show it: «نافـد (بإمكانك …)» -> «نافد»."""
    return re.split(r"\s*\(", (text or "").replace("ـ", ""))[0].strip()


def archive_card(row: tuple) -> dict | None:
    r = dict(zip(_ARCHIVE_COLS, row))
    found_id = _CARD_ID.search(r["url"] or "")
    if not found_id:
        return None
    cover = r["cover_url"]
    isbn = r["isbn_norm"] if r["isbn_norm"] and bd.valid_isbn(r["isbn_norm"]) else (r["isbn"] or "").replace("-", "")
    card = {"id": found_id.group(1), "title": r["title"] or "", "author": r["author"] or "",
            "publisher": r["publisher"] or "", "binding": r["format"] or "",
            "price": r["price"], "currency": r["currency"] if r["price"] else None,
            "cover": cover if cover and not re.search(r"nopic|no_?(?:image|cover)", cover, re.I) else None,
            "availability": archive_availability(r["availability"]),
            "fullTitle": r["title"] or "", "rank": r["rank"], "seen": (r["detail_fetched_at"] or "")[:10]}
    if isbn:
        card["isbn"] = isbn
    if r["pages"]:
        card["pages"] = r["pages"]
    return card


def archive_search(book: bd.Book, path: Path | None = None) -> list[dict]:
    """The archive's listings of the book: same title (by the lookup's rules) and author."""
    con, index = archive_open(path)
    series = in_series(book.title, book.author)
    rowids = list(index.get(archive_head(book.title), []))
    if not rowids:
        # Their title may run on past ours without a colon: ask the full-text index for the
        # first words, then let the title rule decide.
        words = [w for w in re.findall(r"\w+", bd._BRACKETS.sub("", book.title).split(" / ")[0]) if len(w) > 1][:3]
        if words:
            query = "title : " + " ".join('"' + w + '"' for w in words)
            try:
                rowids = [r for (r,) in con.execute("SELECT rowid FROM listings_fts WHERE listings_fts MATCH ? LIMIT 300", (query,))]
            except Exception:
                rowids = []
    if not rowids:
        return []
    marks = ",".join("?" * len(rowids))
    rows = con.execute(f"SELECT {', '.join(_ARCHIVE_COLS)} FROM listings WHERE rowid IN ({marks})", rowids).fetchall()
    cards = [c for c in map(archive_card, rows) if c]
    if not book.author:
        # With no author to confirm it, only the very same title will do: «شرح قانون العقوبات
        # القطري» is not «شرح قانون العقوبات».
        whole = clean_title(book.title, whole=True)
        return [c for c in cards if clean_title(c["title"], whole=True) == whole]
    return [c for c in cards if title_matches(book.title, c["title"], series) and author_matches(book.author, [c["author"]])]


def archive_lookup(book: bd.Book) -> dict:
    """neelwafurat_lookup's answer, read from the archive. A book the archive cannot match
    keeps the match an earlier lookup on the store found."""
    every = archive_search(book)
    cards = [c for c in every if on_paper(c["binding"])]
    old = _PREVIOUS.get(bd.edition_key(book.title, book.author, book.publisher)) or {}
    lost_cover, before = None, old.get("match") or {}
    if not on_paper(before.get("binding")):
        # An earlier lookup chose an e-book: only its cover, the printed book's own, is still of use.
        lost_cover, old = before.get("cover") or before.get("otherCover"), {}
    kept = {k: v for k, v in old.items() if k not in ("title", "author", "publisher")}
    if not cards and lost_cover:
        # The store has no printed copy: no id, so no link, price or ISBN, just the picture.
        return {"match": {"title": before["title"], "author": before["author"], "publisher": before.get("publisher", ""),
                          "binding": "", "edition": False, "otherCover": lost_cover}}
    if not cards:
        return kept if old.get("match") else {"match": None}
    ranks = [c["rank"] for c in every if c.get("rank")]
    rank = {"rank": min(ranks)} if ranks else {}  # the work's best-selling listing, any edition, format or store
    same = [c for c in cards if bd.same_publisher(book.publisher, c["publisher"])]
    if not same and (old.get("match") or {}).get("edition"):
        # The store's own search found this edition and the archive does not (another title
        # or spelling): keep that match, with the archive's rank.
        return {**kept, "match": {**old["match"], **rank}}
    before = old.get("match") or {}
    kept_listing = [c for c in same if before.get("edition") and c["id"] == before.get("id")]
    # The listing an earlier lookup chose for this edition stays chosen, so its link, page count
    # and cover do not change under the book; another listing in stock is noted beside it.
    if not same:
        # Another edition: the one linked before stays first among equals (the sort is stable).
        cards = sorted(cards, key=lambda c: c["id"] != before.get("id"))
    chosen = nwf_choose(cards, kept_listing or same)
    match = {k: v for k, v in chosen.items() if k not in ("rank", "seen", "isbn", "pages", "fullTitle")}
    if same:
        match.update({k: chosen[k] for k in ("fullTitle", "isbn", "pages") if chosen.get(k)})
    if before.get("id") == match["id"]:
        # The same listing as before: keep the page count and cover read then (the search
        # result's cover is the store's smaller image; the archive keeps the full-size one).
        match.update({k: before[k] for k in ("pages", "cover") if before.get(k)})
    if match.get("edition") and (before.get("id") == match["id"] or (
            before.get("edition") and bd.same_publisher(before.get("publisher", ""), match["publisher"]))):
        # The same edition: what its page gave before still holds where the archive has a gap.
        match.update({k: before[k] for k in ("fullTitle", "isbn", "pages") if before.get(k) and not match.get(k)})
    if not (match.get("cover") or match.get("otherCover")) and (before.get("cover") or before.get("otherCover")):
        match["otherCover"] = before.get("cover") or before.get("otherCover")
    if lost_cover and not (match.get("cover") or match.get("otherCover")):
        match["otherCover"] = lost_cover
    match.update(rank)
    return {"match": match, "checked": max(c["seen"] for c in cards) or time.strftime("%Y-%m-%d")}


# --- Page size, binding and volumes, for the weight estimate (21 Dec 2026) ----------------
# build_data.estimate_grams() weighs a wish from its listing's page count, size («حجم»), binding
# and volumes. `enrich.py specs --wishlist` copies them from the archive for the listing the site
# links the wish to (build_data.store_entry: one found by hand first). A listing with no page count
# gives way to the in-stock edition noted beside it, then to the work's other paper editions in the
# archive (the middle page count; the wished publisher's first). It reads every book each run: it
# takes seconds, and follows the store cache when a wish's listing changes.
_STORE: dict = {}


def listing_key(card_id: str) -> str:
    """The archive's key for a store id: egb3255-5003254 -> egb5003254."""
    m = re.match(r"([a-z]+)\d+-(\d+)$", card_id or "")
    return m.group(1) + m.group(2) if m else ""


def archive_specs(card_id: str) -> dict | None:
    """The listing's size, binding, volumes and page count in the archive, or None."""
    con, _ = archive_open()
    row = con.execute("SELECT size, format, volumes, pages FROM listings WHERE listing_id = ?",
                      (listing_key(card_id),)).fetchone()
    if not row:
        return None
    size, binding, volumes, pages = row
    return {"size": size or "", "binding": binding or "", "volumes": volumes or 1, "pages": pages or 0}


def store_caches() -> dict:
    """The store's two caches, as build_data.read_enrichment() gives them."""
    if not _STORE:
        for source in ("neelwafurat", "neelwafurat-manual"):
            _STORE[source] = {k: {**v["match"], **({"checked": v["checked"]} if v.get("checked") else {})}
                              for k, v in read_cache(source).items() if v.get("match")}
    return _STORE


def specs_lookup(book: bd.Book) -> dict:
    entry = bd.store_entry(book, store_caches())
    for n, card_id in enumerate([entry.get("id"), (entry.get("inStockElsewhere") or {}).get("id")]):
        if not card_id:
            continue
        found = archive_specs(card_id)
        if found is None and n == 0 and entry.get("pages"):
            # Not in the archive, but the store's page gave a page count: the size is unknown.
            found = {"size": "", "binding": entry.get("binding") or "", "volumes": 1, "pages": 0}
        if found is None or not on_paper(found["binding"]):
            continue
        pages = found["pages"] or (entry.get("pages") if n == 0 else 0)
        if pages:
            basis = "edition" if n == 0 and entry.get("edition") else "otherEdition"
            return {"match": {"id": card_id, **found, "pages": int(pages), "basis": basis}}
    editions = []
    for card in archive_search(book):
        found = archive_specs(card["id"])
        if found and found["pages"] and on_paper(found["binding"]):
            editions.append((bd.same_publisher(book.publisher, card["publisher"]) if book.publisher else False,
                             card["id"], found))
    if not editions:
        return {"match": None}
    same = [e for e in editions if e[0]]
    pool = sorted(same or editions, key=lambda e: (e[2]["pages"], e[1]))
    _, card_id, found = pool[len(pool) // 2]
    return {"match": {"id": card_id, **found, "basis": "edition" if same else "otherEdition"}}


# Each source: how a book is keyed in its cache, the lookup, and the pause after it.
SOURCES = {
    # source: (cache key, lookup, pause between books, does a cached match still pass the rules?)
    "openlibrary": (lambda b: bd.lookup_key(b.title, b.author), openlibrary_lookup, 1.0,
                    lambda e, m: title_matches(e["title"], m["title"], in_series(e["title"], e["author"]))
                    and author_matches(e["author"], m["authors"])),
    "wikipedia": (lambda b: bd.lookup_key(b.title, b.author), wikipedia_lookup, WIKI_PAUSE,
                  lambda e, m: title_matches(e["title"], m["title"], in_series(e["title"], e["author"]))
                  and author_matches(e["author"], m["authors"]) and not m["page"].startswith(LIST_PAGES)),
    "oleditions": (lambda b: bd.edition_key(b.title, b.author, b.publisher), oleditions_lookup, 1.0,
                   lambda e, m: title_matches(e["title"], m["title"], in_series(e["title"], e["author"]))
                   and author_matches(e["author"], m["authors"])
                   and own_edition(bd.Book(0, e["title"], e["author"], "", e["publisher"], "", "", ""),
                                   m["publisher"], m["isbn"])),
    "neelwafurat": (lambda b: bd.edition_key(b.title, b.author, b.publisher), neelwafurat_lookup, NWF_PAUSE,
                    lambda e, m: truncated_title_matches(e["title"], m["title"], in_series(e["title"], e["author"]))
                    and author_matches(e["author"], [m["author"]]) and on_paper(m.get("binding"))),
    # Read from the archive only; every book is read again each run (see specs_lookup).
    "specs": (lambda b: bd.edition_key(b.title, b.author, b.publisher), specs_lookup, 0.0, lambda e, m: True),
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


def wishlist_books(xlsx: Path, key) -> list[tuple[str, bd.Book]]:
    """(key, book) for each distinct wishlist item, as a Book with no shelf, so the
    same lookups find its cover, store link and, for the same edition, its price."""
    import openpyxl

    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    try:
        wishes = bd.read_wishlist(wb, bd.Report())
    finally:
        wb.close()
    seen, books = set(), []
    for w in wishes:
        b = bd.Book(w.row, w.title, w.author, "", w.publisher, "", "", "")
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
    parser.add_argument("--retry", action="store_true",
                        help="look up again the cached books that have no match or no cover")
    parser.add_argument("--wishlist", action="store_true", help="look up the Wishlist's books instead")
    parser.add_argument("--archive", nargs="?", type=Path, const=ARCHIVE, default=None,
                        help="neelwafurat and specs: read Nasser's local copy of the store instead of the site")
    args = parser.parse_args(argv)

    key, lookup, pause, still_matches = SOURCES[args.source]
    if args.source == "specs":
        args.archive = args.archive or ARCHIVE
        args.refresh = True
    if args.archive:
        if args.source not in ("neelwafurat", "specs"):
            parser.error("--archive works with neelwafurat and specs only")
        if not args.archive.exists():
            parser.error(f"no archive at {args.archive}")
        archive_open(args.archive)
        if args.source == "neelwafurat":
            lookup, pause = archive_lookup, 0.0
    books = catalogue_books(args.xlsx, key)  # also fills SERIES, which the title rules need
    if args.wishlist:
        books = wishlist_books(args.xlsx, key)
    cache = read_cache(args.source)
    _PREVIOUS.clear()
    _PREVIOUS.update(cache)
    # Matching rules get stricter over time. A cached match that fails them now is
    # dropped, so the book is looked up again below.
    stale = [k for k, v in cache.items() if v.get("match") and not still_matches(v, v["match"])]
    for k in stale:
        print(f"  Cached match no longer passes, looking it up again: {cache[k]['title']!r}", flush=True)
        del cache[k]
    def missing(k: str) -> bool:
        m = cache[k].get("match")
        return not m or not (m.get("cover") or m.get("otherCover"))

    todo = [(k, b) for k, b in books if args.refresh or k not in cache or (args.retry and missing(k))]
    if args.source == "oleditions":
        # Only books with a publisher whose own edition Neel wa Furat has no ISBN for.
        nwf = read_cache("neelwafurat")
        has_isbn = {k for k, v in nwf.items() if (v.get("match") or {}).get("edition") and v["match"].get("isbn")}
        todo = [(k, b) for k, b in todo if b.publisher and k not in has_isbn]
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
        if i % (500 if pause == 0 else 25) == 0 or i == len(todo):
            save_cache(args.source, cache)
            print(f"  [{i}/{len(todo)}] {found} matched so far", flush=True)
        time.sleep(pause)
    save_cache(args.source, cache)
    matched = sum(1 for v in cache.values() if v.get("match"))
    print(f"Done. {matched} of {len(cache)} cached books have a match.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
