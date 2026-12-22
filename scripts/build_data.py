#!/usr/bin/env python3
"""Build the site's data files from the catalogue export.

Reads data/library.xlsx (sheets "Catalogue" and "Wishlist", exported from the
Claude Sheet "Home library catalogue") and writes:

    site/data/books.json      the books visitors can browse
    site/data/wishlist.json   the gift and book-fair wishlist

Only the fields listed under "Privacy defaults" in CLAUDE.md are written. The
build stops with a list of problems if a header was renamed or a shelf code is
not valid, and it audits its own output for leaks before writing anything.

Usage (from the repo root):

    python3 scripts/build_data.py                 # data/library.xlsx
    python3 scripts/build_data.py path/to/file.xlsx
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import math
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_XLSX = ROOT / "data" / "library.xlsx"
SITE_DIR = ROOT / "site"

CATALOGUE_SHEET = "Catalogue"
CATALOGUE_HEADERS = ("Title", "Author", "Vol.", "Publisher", "Category", "Shelf", "Notes")
# Column H ("Search key") is a spill formula in the Sheet. It is ignored and recomputed here.
# Column I ("Read") is a checkbox Nasser ticks for books he has read. It is optional.
READ_HEADER = "Read"
ISBN_HEADER = "ISBN"  # Catalogue column J, added 18 Dec 2026: an ISBN Nasser typed in himself

WISHLIST_SHEET = "Wishlist"
WISHLIST_HEADER_ROW = 4  # rows 1-3 hold summary cells and a note
WISHLIST_HEADERS = ("Title", "Author", "Publisher", "Priority", "Max price (EGP)",
                    "Already own?", "Bought", "Price paid (EGP)")

OFF_SHELF = "Off-shelf (desk stack)"
UNCONFIRMED = "Unconfirmed"
SHELF_RE = re.compile(r"^[1-9]-[1-7]$")
EMPTY_CABINETS = {6}  # cabinet 6 holds DVDs and is not catalogued
PRIORITIES = ("High", "Medium", "Low")

# What may appear in the published JSON. Anything else fails the audit.
BOOK_FIELDS = {"id", "title", "author", "vol", "publisher", "category", "lang", "shelf", "key",
               "isbn", "pages", "price", "currency", "cover", "store", "rating", "ratings", "read", "about"}
ABOUT_FIELDS = {"text", "url", "title", "lang"}  # a Wikipedia excerpt (CC BY-SA 4.0), see enrich.py
ABOUT_MAX = 401  # enrich.EXCERPT_MAX plus a closing "…"
WIKIPEDIA = ("https://ar.wikipedia.org/wiki/", "https://en.wikipedia.org/wiki/")
# An infobox's name that Wikipedia's plain-text extract sometimes leaves at the start.
_TEMPLATE_LEFTOVER = re.compile(r"^\s*(?:قالب|Template):\s*بطاقة كتاب\s*")


def clean_excerpt(text: str) -> str:
    return _TEMPLATE_LEFTOVER.sub("", text)
WISH_FIELDS = {"id", "title", "author", "publisher", "key", "priority", "price", "bought", "owned",
               "cover", "store", "storePrice", "availability", "order", "score", "points", "evidence", "readers", "about",
               "fair", "popular", "isbn", "pages", "weight"}
WEIGHT_FIELDS = {"grams", "basis"}
# What a wish's weight rests on: its own edition's page count, another edition's, or none
# (a typical wish's weight, the middle of the others).
WEIGHT_BASES = {"edition", "otherEdition", "typical"}
EVIDENCE_FIELDS = {"src", "year", "result", "rank", "langs"}
READERS_FIELDS = {"avg", "count"}
POINTS_FIELDS = {"prizes", "readers", "fit", "popularity"}
POPULAR_FIELDS = {"rank", "checked"}
WHY_HEADER = "Why recommended"  # Wishlist column I: the outside evidence for each row
STORE_PRICE_FIELDS = {"amount", "currency", "checked"}
AVAILABILITY_FIELDS = {"status", "checked"}
# Wishlist columns O and P (added 19 Dec 2026, optional): the wish's stand at the Cairo book fair,
# «L3 · Hall 3» with «· other edition: …» or «· ask first» where they apply, and its stop on the
# walking route. site/data/fair.json holds the hall maps and the stands' names.
FAIR_STAND_HEADER = "Fair stand"
FAIR_STOP_HEADER = "Fair stop"
NOT_AT_FAIR = "Not at the fair"
ALREADY_OWN = "Already own"
FAIR_STAND_RE = re.compile(r"^([A-Z]\d{1,3}) · Hall ([1-9])(?: · other edition: (.+?))?( · ask first)?$")
FAIR_CODE = re.compile(r"^[A-Z]\d{1,3}$")
FAIR_FIELDS = {"stop", "stand", "hall", "edition", "ask", "absent"}
STORE_STATUSES = {"soldOut", "reprinting", "withdrawn"}  # the site's words for them are in i18n.js

DEFAULT_CONFIG = {
    "showWishlistPrices": False,
    "showShelves": True,
    "excludeUnconfirmed": True,
    "showRetailPrices": False,  # the store's current price for books in the library
    "showReadStatus": False,    # the Sheet's Read column
    "minRatings": 5,            # hide an average rating backed by fewer votes than this
}
ENRICHMENT_DIR = ROOT / "data" / "enrichment"


# --- Search normalization (must match the Sheet; see CLAUDE.md) -------------

_MARKS = re.compile("[\u064B-\u0652\u0640]")  # tashkeel (fathatan to sukun) and tatweel
_SWAPS = (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ة", "ه"), ("ى", "ي"))


def normalize(text: str) -> str:
    """Return the search key the Sheet computes for `text`.

    Lowercase, drop tashkeel and tatweel, fold the hamza forms of alef, taa
    marbuta and alef maqsura, then delete every "ال" (anywhere, on purpose, so
    results match the Sheet). site/js/normalize.js is the same function.
    """
    s = _MARKS.sub("", text.lower())
    for old, new in _SWAPS:
        s = s.replace(old, new)
    return s.replace("ال", "")


def query_tokens(query: str) -> list[str]:
    return normalize(query).split()


def matches(key: str, tokens: list[str]) -> bool:
    """Every query word appears somewhere in the key (the site's search rule)."""
    return all(t in key for t in tokens)


# --- Reading the workbook -----------------------------------------------------

class BuildError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass
class Book:
    row: int
    title: str
    author: str
    vol: str
    publisher: str
    category: str
    shelf: str
    notes: str
    read: bool = False
    isbn: str = ""  # from the Sheet's ISBN column; wins over every looked-up ISBN


@dataclass
class Wish:
    row: int
    title: str
    author: str
    priority: str
    price: float | None
    bought: bool
    sheet_says_owned: bool | None  # None when the export has no cached formula value
    publisher: str = ""
    why: str = ""  # column I, the outside evidence ("; "-separated)
    fair: dict | None = None  # columns O and P, see read_fair


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.lines: list[str] = []


def cell_text(value, where: str, report: Report) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        report.errors.append(f"{where}: holds a date ({value}). Type it as text in the Sheet.")
        return str(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))  # a title such as 1919 arrives as the number 1919.0
    return " ".join(str(value).split()) if "\n" in str(value) else str(value).strip()


def column_letter(index: int) -> str:
    return chr(ord("A") + index)


def check_headers(sheet: str, row: int, found: tuple, expected: tuple, report: Report) -> None:
    found = tuple(found) + (None,) * len(expected)
    for i, want in enumerate(expected):
        got = "" if found[i] is None else str(found[i]).strip()
        if got != want:
            report.errors.append(
                f"{sheet} row {row}, column {column_letter(i)}: expected the header {want!r} "
                f"but found {got!r}. Rename it back in the Sheet, or update scripts/build_data.py."
            )


def get_sheet(wb, name: str):
    if name not in wb.sheetnames:
        raise BuildError([f"The workbook has no sheet named {name!r}. Sheets found: {', '.join(wb.sheetnames)}."])
    return wb[name]


def valid_isbn(isbn: str) -> bool:
    """A real ISBN: 10 or 13 characters whose check digit adds up. A 13-digit one starts
    978 or 979 (other 13-digit numbers, such as 628… or 622…, are shop barcodes)."""
    isbn = str(isbn)
    if len(isbn) == 13 and isbn.isdigit() and isbn.startswith(("978", "979")):
        return sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(isbn)) % 10 == 0
    if len(isbn) == 10 and isbn[:9].isdigit() and (isbn[9].isdigit() or isbn[9] in "Xx"):
        total = sum((10 - i) * int(d) for i, d in enumerate(isbn[:9])) + (10 if isbn[9] in "Xx" else int(isbn[9]))
        return total % 11 == 0
    return False


def sheet_isbn(value, where: str, report: Report) -> str:
    """An ISBN typed into the Sheet. The Sheet stores one that is all digits as a
    number, which loses an ISBN-10's leading zero; that is put back."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        text = str(int(value))
        text = text.zfill(10) if len(text) < 10 else text
    else:
        text = re.sub(r"[\s-]", "", str(value)).upper()
    if not valid_isbn(text):
        report.warnings.append(f"{where}: {value!r} is not a valid ISBN (its check digit is wrong), so it is left out.")
        return ""
    return text


def read_catalogue(wb, report: Report) -> list[Book]:
    rows = get_sheet(wb, CATALOGUE_SHEET).iter_rows(values_only=True)
    header = tuple(next(rows, ())) + (None,) * 9
    check_headers(CATALOGUE_SHEET, 1, header, CATALOGUE_HEADERS, report)
    read_column = header.index(READ_HEADER) if READ_HEADER in header else None
    isbn_column = header.index(ISBN_HEADER) if ISBN_HEADER in header else None
    books = []
    for rownum, row in enumerate(rows, start=2):
        row = tuple(row) + (None,) * 9
        where = f"{CATALOGUE_SHEET} row {rownum}"
        cells = [cell_text(row[i], f"{where}, column {column_letter(i)}", report) for i in range(7)]
        if not any(cells):
            continue
        book = Book(rownum, *cells)
        if read_column is not None:
            book.read = row[read_column] is True or str(row[read_column]).strip().upper() == "TRUE"
        if isbn_column is not None and row[isbn_column] not in (None, ""):
            book.isbn = sheet_isbn(row[isbn_column], f"{where}, column {column_letter(isbn_column)}", report)
        if not book.title:
            report.errors.append(f"{where}: the title is blank.")
        if book.shelf not in (OFF_SHELF, UNCONFIRMED):
            if not SHELF_RE.match(book.shelf) or int(book.shelf[0]) in EMPTY_CABINETS:
                report.errors.append(
                    f"{where}: shelf {book.shelf!r} is not a valid code. Use cabinet-shelf such as 3-5 "
                    f"(cabinets 1-5 and 7-9, shelves 1-7), {OFF_SHELF!r} or {UNCONFIRMED!r}."
                )
        books.append(book)
    return books


def parse_price(value, where: str, report: Report) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value) if float(value).is_integer() else float(value)
    digits = re.sub(r"[^\d.]", "", str(value))
    try:
        number = float(digits)
    except ValueError:
        report.errors.append(f"{where}: the max price {value!r} is not a number.")
        return None
    return int(number) if number.is_integer() else number


# A remark about an order, written where the publisher goes. Never published.
NOT_A_PUBLISHER = re.compile(r"(?i)\border(ed)?\b|shelves")


def read_wishlist(wb, report: Report) -> list[Wish]:
    rows = get_sheet(wb, WISHLIST_SHEET).iter_rows(min_row=WISHLIST_HEADER_ROW, values_only=True)
    header = tuple(next(rows, ()))
    check_headers(WISHLIST_SHEET, WISHLIST_HEADER_ROW, header, WISHLIST_HEADERS, report)
    has_why = len(header) > 8 and str(header[8] or "").strip() == WHY_HEADER
    names = [str(h or "").strip() for h in header]
    stand_col = names.index(FAIR_STAND_HEADER) if FAIR_STAND_HEADER in names else None
    stop_col = names.index(FAIR_STOP_HEADER) if FAIR_STOP_HEADER in names else None
    wishes = []
    for rownum, row in enumerate(rows, start=WISHLIST_HEADER_ROW + 1):
        row = tuple(row) + (None,) * max(9, len(header))
        where = f"{WISHLIST_SHEET} row {rownum}"
        title, author, publisher, priority = (
            cell_text(row[i], f"{where}, column {column_letter(i)}", report) for i in range(4)
        )
        if not title:
            # The Sheet's dropdowns, checkboxes and formulas run below the last item.
            if author or publisher or row[4] not in (None, "") or row[7] not in (None, ""):
                report.errors.append(f"{where}: has details but no title.")
            continue
        if not priority:
            report.warnings.append(f"{where}: no priority, so it is listed as Low.")
            priority = "Low"
        elif priority not in PRIORITIES:
            report.errors.append(f"{where}: priority {priority!r} should be High, Medium or Low.")
        already = row[5]
        sheet_says = None if already in (None, "") else str(already).lstrip().startswith("⚠")
        bought = row[6] is True or str(row[6]).strip().upper() == "TRUE"
        price = parse_price(row[4], f"{where}, column E", report)
        if NOT_A_PUBLISHER.search(publisher):
            # Three rows carry a remark about a 2024 order in the Publisher column.
            publisher = ""
        why = cell_text(row[8], f"{where}, column I", report) if has_why else ""
        fair = None
        if stand_col is not None:
            fair = read_fair(row[stand_col], row[stop_col] if stop_col is not None else None, where, report)
        wishes.append(Wish(rownum, title, author, priority, price, bought, sheet_says, publisher, why, fair))
    return wishes


def read_fair(stand, stop, where: str, report: Report) -> dict | None:
    """Columns O and P: «L3 · Hall 3» and the stop number become {"stop", "stand", "hall"}, plus
    "edition" (the route buys another edition, from that publisher) and "ask" (the stand only shares
    the publisher's name). «Not at the fair» becomes {"absent": True}; blank and «Already own», None."""
    text = " ".join(str(stand or "").split())
    if not text or text == ALREADY_OWN:
        return None
    if text == NOT_AT_FAIR:
        return {"absent": True}
    match = FAIR_STAND_RE.match(text)
    if not match:
        report.warnings.append(f"{where}, column {FAIR_STAND_HEADER!r}: {text!r} is not a stand the site can read, "
                               "so the book is left off the fair route.")
        return None
    number = None
    if isinstance(stop, (int, float)) and not isinstance(stop, bool) and stop == int(stop) and stop > 0:
        number = int(stop)
    elif isinstance(stop, str) and stop.strip().isdigit() and int(stop) > 0:
        number = int(stop)
    if number is None:
        report.warnings.append(f"{where}: stand {match[1]} has no stop number in {FAIR_STOP_HEADER!r}, "
                               "so the book is left off the fair route.")
        return None
    fair = {"stop": number, "stand": match[1], "hall": int(match[2])}
    if match[3]:
        fair["edition"] = match[3].strip()
    if match[4]:
        fair["ask"] = True
    return fair


def check_fair_stands(items: list[dict], fair_map: dict) -> list[str]:
    """Warnings for wishes placed at a stand that site/data/fair.json does not have in that hall."""
    stands = fair_map.get("stands") or {}
    warnings = []
    for item in items:
        fair = item.get("fair") or {}
        if "stand" in fair and (stands.get(fair["stand"]) or {}).get("hall") != fair["hall"]:
            warnings.append(f"Wishlist {item['title']!r}: stand {fair['stand']} in Hall {fair['hall']} is not on "
                            "the fair maps (site/data/fair.json), so the page lists it without a place on the map.")
    return warnings


# --- Turning rows into published records -------------------------------------

_ARABIC_LETTER = re.compile("[\u0600-\u06FF]")
_BRACKETS = re.compile(r"\s*[(\[][^)\]]*[)\]]")


def language(category: str, title: str) -> str:
    if category.startswith("English") or category == "Engineering":
        return "en"
    if not category and title and not _ARABIC_LETTER.search(title):
        return "en"  # uncategorised Latin-script title
    return "ar"


def shelf_sort_key(book: Book) -> tuple:
    """Cabinet, then shelf top (1) to bottom (7), then the Sheet's own row order."""
    if SHELF_RE.match(book.shelf):
        cabinet, shelf = map(int, book.shelf.split("-"))
        return (0, cabinet, shelf, book.row)
    return (1 if book.shelf == OFF_SHELF else 2, 0, 0, book.row)


_LONG_VOWELS = re.compile("[اويىءؤئ]")
_SERIES_AUTHOR = "مصطفي محمود"  # Vol. holds his series number, not a volume (CLAUDE.md)


def surnames(author: str) -> set[str]:
    """The last word of each author's name, without long vowels or hamza seats, so
    transliterations such as جيورجيو / جورجيو and د. فلان / فلان compare equal."""
    keys = set()
    for name in re.split("[،,]", author):
        words = [w for w in normalize(name).split() if "." not in w]
        if words:
            keys.add(_LONG_VOWELS.sub("", words[-1]) or words[-1])
    return keys


def same_author(a: set[str], b: set[str]) -> bool:
    return not a or not b or bool(a & b)


# --- Is this the same writer? (the buying order's author point) --------------
# surnames() is too loose to say that two people are one: with long vowels gone,
# الأشعري and الشعراوي both read شعر, and on 20 Dec 2026 about 160 of the 249 wishes
# that got the author point got it from a stranger who shares a surname. It still keys
# the lookup caches, so it stays as it is; the author point uses this stricter rule.

class Writer(NamedTuple):
    key: str           # the whole name, normalized (for the hand-checked lists below)
    first: str         # «عبد الوهاب» and «أبو الحسن» count as one first name
    middle: tuple
    last: str | None   # «نصر الله» counts as one surname; None for a one-word name


_NAME_TITLES = {"د", "دكتور", "شيخ", "امام", "استاذ", "سيد", "واخرون", "اخرون"}
_NAME_FIRST_JOIN = {"عبد", "ابو", "ابي", "ابن", "بن", "ام"}
_NAME_LAST_JOIN = {"له", "دين"}  # «الله», «الدين» once their «ال» is dropped
# Exceptions to the rule, checked by hand (20 Dec 2026), as normalized whole names.
SAME_WRITERS = {frozenset({"قسطنطين جيورجيو", "كونستانتان فيرجيل جورجيو"})}  # C. Virgil Gheorghiu
DIFFERENT_WRITERS = {frozenset({"محمد ربيع", "محمد شحاته ربيع"})}  # a novelist; a psychology professor


def writers(author: str) -> list[Writer]:
    """Each person named in an Author cell. A credit such as «ترجمة: …» names a
    translator, not an author, and is skipped. Unlike normalize(), «ال» is dropped
    only at the start of a word, so «صالح» stays «صالح»."""
    out = []
    for name in re.split("[،,]", author or ""):
        if ":" in name:
            continue
        s = _MARKS.sub("", name.lower())
        for old, new in _SWAPS:
            s = s.replace(old, new)
        words = []
        for w in s.split():
            if "." in w:
                continue  # initials and titles written with a dot (د. ، أ.د. ، ر.)
            if w.startswith("ال") and len(w) > 2:
                w = w[2:]
            if w and w != "ال" and w not in _NAME_TITLES:
                words.append(w)
        if not words:
            continue
        first, rest = words[0], words[1:]
        if first in _NAME_FIRST_JOIN and rest:
            first, rest = f"{first} {rest[0]}", rest[1:]
        last = None
        if rest:
            last, rest = rest[-1], rest[:-1]
            if last in _NAME_LAST_JOIN and rest:
                last, rest = f"{rest[-1]} {last}", rest[:-1]
        out.append(Writer(" ".join(words), first, tuple(rest), last))
    return out


def _edits(a: str, b: str) -> int:
    """Levenshtein distance."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _same_word(a: str, b: str) -> bool:
    """The same name give or take its long vowels, at most two of them (همسون / هامسون,
    همينغوي / همنغواي), and one if the rest is short. الأشعري / الشعراوي differ by three."""
    if a == b:
        return True
    rest = _LONG_VOWELS.sub("", a)
    return rest == _LONG_VOWELS.sub("", b) and _edits(a, b) <= (2 if len(rest) >= 3 else 1)


def _same_first_name(a: str, b: str) -> bool:
    """Stricter: one long vowel may stand for another (ميشال / ميشيل), but none may be
    added, since محمد / محمود, حسن / حسين and عمر / عامر are different names."""
    return a == b or (len(a) == len(b) and _LONG_VOWELS.sub("", a) == _LONG_VOWELS.sub("", b)
                      and _edits(a, b) == 1)


def same_writer(a: Writer, b: Writer) -> bool:
    """The same person: first names agree and surnames agree, and where both names have
    middle names, the shorter one's are all in the longer one (so غازي القصيبي is
    غازي عبد الرحمن القصيبي, but محمد حسنين هيكل is not محمد حسين هيكل). A one-word name
    (ثربانتس) is compared with the other's surname."""
    pair = frozenset({a.key, b.key})
    if pair in SAME_WRITERS or a.key == b.key:
        return True
    if pair in DIFFERENT_WRITERS:
        return False
    if a.last is None or b.last is None:
        one, other = (a, b) if a.last is None else (b, a)
        target = other.last if other.last is not None else other.first
        return len(_LONG_VOWELS.sub("", one.first)) >= 3 and _same_word(one.first, target)
    if not (_same_first_name(a.first, b.first) and _same_word(a.last, b.last)):
        return False
    if a.middle and b.middle:
        short, long_ = sorted((a.middle, b.middle), key=len)
        return all(any(_same_word(x, y) for y in long_) for x in short)
    return True


def title_words(title: str) -> str:
    """Normalized title without bracketed remarks, padded for whole-word matching."""
    return " " + " ".join(normalize(_BRACKETS.sub("", title)).split()) + " "


def owns(wish: Wish, catalogue: list[tuple[str, set[str]]]) -> bool:
    """Already in the library: the wish's title words appear, as whole words, in a
    catalogue title, and the authors share a surname (unless either is blank)."""
    words = title_words(wish.title)
    if not words.strip():
        return False
    wanted = surnames(wish.author)
    return any(words in title and same_author(wanted, names) for title, names in catalogue)


def short_id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:8]


# --- Extra details from outside sources (scripts/enrich.py) ------------------

OL_COVER = "https://covers.openlibrary.org/b/id/{}-M.jpg"
NWF_ITEM = "https://www.neelwafurat.com/itempage.aspx?id="
# The store answers a book page with a server error unless the link names the
# section it was found in (checked 19 Dec 2026), so every link ends with this.
NWF_ITEM_END = "&search=books"
NWF_LINK = re.compile(re.escape(NWF_ITEM) + r"[\w-]+" + re.escape(NWF_ITEM_END) + "$")


def nwf_link(item_id: str) -> str:
    return NWF_ITEM + item_id + NWF_ITEM_END
# A cover from aseeralkotb is downloaded once into site/covers/ (scripts/aseeralkotb.py)
# and served from the site, so it is a relative path.
LOCAL_COVERS = "covers/asr-"
COVER_HOSTS = ("https://covers.openlibrary.org/b/id/", "https://www.neelwafurat.com/images/", LOCAL_COVERS)


def local_cover(match: dict) -> str | None:
    """The downloaded aseeralkotb cover, if the file is really there."""
    cover = match.get("cover")
    return cover if cover and cover.startswith(LOCAL_COVERS) and (SITE_DIR / cover).is_file() else None

# Words that say what kind of firm a publisher is, not which one.
_PUBLISHER_WORDS = {normalize(w) for w in (
    "دار مكتبة مؤسسة شركة منشورات مجموعة للنشر النشر والنشر والتوزيع التوزيع للتوزيع للطباعة الطباعة "
    "والطباعة للترجمة والترجمة للكتب للثقافة والثقافة و "
    "publishing publishers publisher books press ltd limited inc group house & and the"
).split()}


def lookup_key(title: str, author: str) -> str:
    """One key per work: the normalized title plus the authors' surnames. Volumes and
    copies of a work share it, so each work is looked up once."""
    return " ".join(normalize(_BRACKETS.sub("", title)).split()) + "|" + ",".join(sorted(surnames(author)))


def publisher_words(publisher: str) -> frozenset:
    words = re.sub("[،,&/()-]", " ", normalize(publisher)).split()
    return frozenset(w for w in words if w not in _PUBLISHER_WORDS)


def same_publisher(a: str, b: str) -> bool:
    """دار التنوير = دار التنوير للطباعة والنشر; عصير الكتب = دار عصير الكتب للنشر والتوزيع."""
    x, y = publisher_words(a), publisher_words(b)
    return bool(x and y) and (x <= y or y <= x)


def edition_key(title: str, author: str, publisher: str) -> str:
    """One key per edition: the work's key plus the publisher's distinctive words."""
    return lookup_key(title, author) + "|" + " ".join(sorted(publisher_words(publisher)))


def read_enrichment(folder: Path = ENRICHMENT_DIR) -> dict[str, dict]:
    """{source: {lookup key: match}} from the caches enrich.py writes. Unmatched works are left out."""
    sources = {}
    for path in sorted(folder.glob("*.json")) if folder.exists() else []:
        entries = json.loads(path.read_text(encoding="utf-8"))
        sources[path.stem] = {e["key"]: {**e["match"], **({"checked": e["checked"]} if e.get("checked") else {})}
                             for e in entries if e.get("match")}
    return sources


def split_volumes(books: list[Book]) -> set[str]:
    """Works the library holds as several volumes under one title (الجريمة والعقاب 1
    and 2). A store listing or a page count describes the whole work or one volume,
    never each, so these books get no ISBN, page count or price."""
    vols: dict[str, set[str]] = {}
    for b in books:
        if b.vol and _SERIES_AUTHOR not in normalize(b.author):
            vols.setdefault(lookup_key(b.title, b.author), set()).add(str(b.vol))
    return {k for k, v in vols.items() if len(v) > 1}


def extra_details(book: Book, enrichment: dict, config: dict, split: set[str] = frozenset()) -> dict:
    """ISBN, pages, cover, price, store link, rating and Wikipedia excerpt, where a source matched the book.

    Neel wa Furat is matched per edition (same publisher) or, failing that, per work.
    Only an edition match gives the ISBN, page count and price; a work match gives the
    store link and, if nothing better exists, another edition's cover. Ratings come
    from Open Library, which is matched per work. A volume of a work in `split` (see
    split_volumes) gets the link, cover and rating only.
    """
    work = lookup_key(book.title, book.author)
    ol = enrichment.get("openlibrary", {}).get(work) or {}
    nwf = enrichment.get("neelwafurat", {})
    store = nwf.get(edition_key(book.title, book.author, book.publisher)) or {}
    if not store and book.publisher:
        # A publisher added to the Sheet later changes the book's key. Until its edition is
        # looked up, the work match found without a publisher still gives the link and cover.
        store = {k: v for k, v in (nwf.get(edition_key(book.title, book.author, "")) or {}).items()
                 if k in ("id", "cover", "otherCover")}
    edition = store if store.get("edition") else {}
    if work in split:
        ol = {k: v for k, v in ol.items() if k != "pages"}
        edition = {k: v for k, v in edition.items() if k == "cover"}
    # Open Library's record of the same edition (same publisher), for books whose
    # edition Neel wa Furat does not sell (enrich.py oleditions).
    own = enrichment.get("oleditions", {}).get(edition_key(book.title, book.author, book.publisher)) or {}
    # aseeralkotb's listing of the same edition, from Nasser's copy of its data.
    asr = enrichment.get("aseeralkotb", {}).get(edition_key(book.title, book.author, book.publisher)) or {}
    if work in split:
        own = {}
        asr = {k: v for k, v in asr.items() if k == "cover"}
    out = {}
    # Stores and dumps carry made-up numbers and barcodes, so a looked-up ISBN must be valid.
    looked_up = [str(c.get("isbn")).replace("-", "").strip().upper() for c in (edition, own, asr) if c.get("isbn")]
    isbn = book.isbn or next((i for i in looked_up if valid_isbn(i)), "")
    if isbn:
        out["isbn"] = isbn
    pages = edition.get("pages") or asr.get("pages") or ol.get("pages")
    if pages:
        out["pages"] = int(pages)
    cover = (edition.get("cover") or (OL_COVER.format(int(own["cover"])) if own.get("cover") else None)
             or (OL_COVER.format(int(ol["cover"])) if ol.get("cover") else None)
             or store.get("cover") or local_cover(asr)
             or store.get("otherCover"))  # the last is another edition's
    if cover:
        out["cover"] = cover
    if config["showRetailPrices"] and edition.get("price") and edition.get("currency"):
        out["price"] = float(edition["price"])
        out["currency"] = str(edition["currency"])
    if store.get("id"):
        out["store"] = nwf_link(store["id"])
    if ol.get("rating") and (ol.get("ratings") or 0) >= config["minRatings"]:
        out["rating"] = round(float(ol["rating"]), 2)
        out["ratings"] = int(ol["ratings"])
    wiki = enrichment.get("wikipedia", {}).get(work) or {}
    if wiki.get("text") and wiki.get("url"):
        out["about"] = {"text": clean_excerpt(wiki["text"]), "url": wiki["url"], "title": wiki.get("page") or wiki.get("title", ""),
                        "lang": wiki.get("lang", "ar")}
    return out


def store_status(availability: str) -> str | None:
    """None while Neel wa Furat has the book in stock (its result card shows no
    availability, or «يتوفر في 48 ساعة»), else soldOut («نافد»), reprinting («تحت الطبع»)
    or withdrawn («ملغى»)."""
    text = str(availability or "").strip()
    if not text or (re.search("متوفر|يتوفر", text) and not re.search("غير|نافد", text)):
        return None
    if "تحت الطبع" in text:
        return "reprinting"
    if re.search("ملغ[ىي]", text):
        return "withdrawn"
    return "soldOut"


def store_entry(wish: Wish, enrichment: dict) -> dict:
    """The wish's Neel wa Furat entry. One Claude found by hand under another title or
    spelling (19 Dec 2026; the lookup's match rules cannot keep those) comes first; the
    lookup's own entry gives it the popularity rank when it has none."""
    key = edition_key(wish.title, wish.author, wish.publisher)
    looked_up = enrichment.get("neelwafurat", {}).get(key) or {}
    by_hand = enrichment.get("neelwafurat-manual", {}).get(key) or {}
    if not by_hand:
        return looked_up
    if looked_up.get("rank") and not by_hand.get("rank"):
        return {**by_hand, "rank": looked_up["rank"], "rankChecked": looked_up.get("checked")}
    return by_hand


def wish_store_details(wish: Wish, enrichment: dict, config: dict) -> dict:
    """Cover and Neel wa Furat link for a wishlist item (`enrich.py neelwafurat --wishlist`).
    The store's price is given only for the same edition (same publisher), with its
    currency and the date it was checked, and only while wishlist prices are shown.

    When that listing is sold out but another edition of the book is in stock, the link
    goes to the one in stock (title and author matter more than the edition). When no
    edition is in stock, `availability` says so («نافد»)."""
    key = edition_key(wish.title, wish.author, wish.publisher)
    entry = store_entry(wish, enrichment)
    asr = enrichment.get("aseeralkotb", {}).get(key) or {}
    out = {}
    cover = entry.get("cover") or local_cover(asr) or entry.get("otherCover")
    if cover:
        out["cover"] = cover
    status = store_status(entry.get("availability", ""))
    elsewhere = entry.get("inStockElsewhere") or {}
    if status and elsewhere.get("id"):
        out["store"] = nwf_link(elsewhere["id"])
        return out  # another edition: no price, no tag
    if entry.get("id"):
        out["store"] = nwf_link(entry["id"])
    if entry.get("edition"):
        # The wished edition's own ISBN and page count (21 Dec 2026), as catalogue books get them.
        if entry.get("isbn") and valid_isbn(str(entry["isbn"])):
            out["isbn"] = str(entry["isbn"])
        if isinstance(entry.get("pages"), int) and entry["pages"] > 0:
            out["pages"] = entry["pages"]
    if status and entry.get("id"):
        out["availability"] = {"status": status, **({"checked": entry["checked"]} if entry.get("checked") else {})}
    if (config["showWishlistPrices"] and entry.get("edition") and entry.get("price")
            and entry.get("currency")):
        out["storePrice"] = {"amount": float(entry["price"]), "currency": str(entry["currency"])}
        if entry.get("checked"):
            out["storePrice"]["checked"] = entry["checked"]
    return out


# --- How much a wish weighs (21 Dec 2026, Nasser asked for a weight estimator) -------------
# Neel wa Furat gives each edition's page size («حجم», in cm), binding, volumes and page count, but
# not its weight; `enrich.py specs --wishlist` copies those from the archive. The formula was fitted
# on the ~900 books in Nasser's aseeralkotb dump that carry a weight other than its default 400 g,
# joined to the store by ISBN: a softcover weighs about 29 g plus 36 g per page for each square
# metre of page (paper of about 72 g/m², two pages to a leaf). On softcovers of known size left
# out of the fit the median error was 3% and 80% were within 13%; «24×17» listings and hard covers
# are much looser (medians of 20% and 11%). The total of 531 books was within about 5%.
WEIGHT_COVER_G = 29        # per volume: cover, endpapers and glue
WEIGHT_PAGE_G_M2 = 36      # per page, per m² of page
WEIGHT_BOARDS_G_M2 = 3000  # a hard cover's boards per m² of page (about 90 g at 21×14), from the
                           # board's weight; the dump holds too few hard covers to fit it
WEIGHT_DEFAULT_AREA = 0.0294  # size unknown: 21×14, the commonest Arabic trade size
# The store shows «24×17» for most of its listings, many of them not measured: books listed so
# weigh, in the middle, like pages of 0.0356 m² (17×24 is 0.0408). «17×24» written the other way
# round is a real size.
WEIGHT_STORE_DEFAULT, WEIGHT_STORE_DEFAULT_AREA = "24×17", 0.0356
_SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*[×xX*]\s*(\d+(?:\.\d+)?)")
_HARD_COVER = re.compile(r"كرتوني|فني|hard|cased", re.I)  # «غلاف كرتوني», «غلاف فني»


def page_area(size: str) -> float:
    """A page's area in m², from the store's size in cm («21×14»)."""
    size = str(size or "").strip()
    if size == WEIGHT_STORE_DEFAULT:
        return WEIGHT_STORE_DEFAULT_AREA
    m = _SIZE.search(size)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        if 8 <= a <= 60 and 8 <= b <= 60:
            return a * b / 10_000
    return WEIGHT_DEFAULT_AREA


def estimate_grams(pages: int, size: str = "", binding: str = "", volumes: int = 1) -> int:
    """A book's weight in grams, to the nearest 10. For a set, `pages` is all its volumes'."""
    volumes = max(int(volumes or 1), 1)
    area = page_area(size)
    grams = volumes * WEIGHT_COVER_G + WEIGHT_PAGE_G_M2 * int(pages) * area
    if _HARD_COVER.search(binding or ""):
        grams += volumes * WEIGHT_BOARDS_G_M2 * area
    return int(round(grams / 10) * 10)


def wish_weight(wish: Wish, enrichment: dict) -> dict:
    """{"weight": {grams, basis}} from the size and page count `enrich.py specs` found for the
    wish's listing, or {} when there are none (the build then gives it a typical weight)."""
    spec = enrichment.get("specs", {}).get(edition_key(wish.title, wish.author, wish.publisher)) or {}
    if not isinstance(spec.get("pages"), int) or spec["pages"] <= 0:
        return {}
    basis = spec.get("basis") if spec.get("basis") in ("edition", "otherEdition") else "otherEdition"
    grams = estimate_grams(spec["pages"], spec.get("size", ""), spec.get("binding", ""), spec.get("volumes") or 1)
    return {"weight": {"grams": grams, "basis": basis}}


# --- Why a wishlist book is recommended (see CLAUDE.md, "Recommendation score") --
# Each piece of evidence in column I, as the Sheet words it, with the points it earns.
# The points follow the ranking that picked the 397 books added on 14 Dec 2026.
EVIDENCE_RULES = [  # (pattern, src, fixed result or None, points by result)
    (r"Arabic Booker (?P<year>\d{4}) (?P<result>winner|shortlist|longlist)", "ipaf", None,
     {"winner": 3, "shortlist": 2, "longlist": 1}),
    (r"International Booker Prize (?:(?P<year>\d{4}) )?(?P<result>winner|shortlist|longlist)", "intlBooker", None,
     {"winner": 2.5, "shortlist": 1.2, "longlist": 0.6}),
    (r"Booker Prize (?:(?P<year>\d{4}) )?(?P<result>winner|shortlist|longlist)", "booker", None,
     {"winner": 2.5, "shortlist": 1.2, "longlist": 0.6}),
    (r"Pulitzer Prize \(fiction\) (?P<result>winner|shortlist)", "pulitzerFiction", None,
     {"winner": 2.5, "shortlist": 1.2}),
    (r"Pulitzer Prize \(non-fiction\) (?P<result>winner|shortlist)", "pulitzerNonfiction", None,
     {"winner": 2.5, "shortlist": 1.2}),
    (r"Baillie Gifford Prize \(non-fiction\) (?P<result>winner|shortlist)", "baillieGifford", None,
     {"winner": 2.5, "shortlist": 1.2}),
    (r"Katara Prize (?P<year>\d{4})", "katara", "winner", {"winner": 2}),
    (r"Naguib Mahfouz Medal (?P<year>\d{4})", "mahfouz", "winner", {"winner": 2}),
    (r"Sheikh Zayed Award \(literature\) (?P<year>\d{4})", "zayedLiterature", "winner", {"winner": 2.5}),
    (r"Sheikh Zayed Award \(young author\) (?P<year>\d{4})", "zayedYoung", "winner", {"winner": 1.5}),
    (r"Sheikh Zayed Award \(development\) (?P<year>\d{4})", "zayedDevelopment", "winner", {"winner": 1.5}),
    (r"Arab Writers Union's 105 best Arabic novels(?: \(#(?P<rank>\d+)\))?", "awu105", "listed", {"listed": 2}),
    (r"Bokklubben World Library \(100 authors' choice\)", "worldLibrary", "listed", {"listed": 2.5}),
    (r"Le Monde's 100 books of the century", "leMonde", "listed", {"listed": 2}),
    (r"Modern Library 100 best novels", "modernLibraryNovels", "listed", {"listed": 2}),
    (r"Modern Library 100 best non-fiction", "modernLibraryNonfiction", "listed", {"listed": 2}),
    (r"Guardian's 100 best novels in English", "guardian", "listed", {"listed": 2}),
    (r"BBC Big Read", "bigRead", "listed", {"listed": 1.5}),
    # Older classics that no prize or list covers: how many Wikipedias have an article on the book
    # (or, for a poet's collected poems, on the poet), from Wikidata's sitelinks. Points: WIKI_POINTS.
    (r"Wikipedia articles in (?P<langs>\d+) languages", "wikiLangs", "listed", None),
    (r"Wikipedia articles on the poet in (?P<langs>\d+) languages", "wikiLangsPoet", "listed", None),
]
EVIDENCE_RULES = [(re.compile(p + "$"), src, fixed, pts) for p, src, fixed, pts in EVIDENCE_RULES]
READERS_RE = re.compile(r"Open Library readers (?P<avg>\d(?:\.\d+)?)/5 \((?P<count>\d+) ratings\)$")
PRIZE_CAP = 6        # prizes and lists together earn at most this
MIN_READERS = 10     # fewer ratings than this say nothing
RANKED_AWU = 3       # a numbered place in the Arab Writers Union list (its top ten) earns this
WIKI_POINTS = ((20, 2.0), (10, 1.5), (5, 1.0), (0, 0.5))  # (at least this many Wikipedias, points)
# Neel wa Furat's popularity rank («المرتبة» on a book's page; 1 is its best seller), the best
# among the work's listings in any store, from Nasser's copy of the store (enrich.py neelwafurat
# --archive). Nasser asked for it on 21 Dec 2026: Arabic books have no open readers' ratings, and
# this is the one sign of how much they are read. It measures sales at one store, not quality.
POPULARITY_POINTS = ((1000, 1.5), (5000, 1.0), (20000, 0.5))  # (rank at most, points)


def parse_evidence(why: str, where: str, report: Report) -> tuple[list[dict], dict | None, float]:
    """Column I -> (evidence items, readers' rating, prize points)."""
    items, readers, points = [], None, 0.0
    for part in (p.strip() for p in why.split(";")):
        if not part:
            continue
        m = READERS_RE.match(part)
        if m:
            readers = {"avg": float(m["avg"]), "count": int(m["count"])}
            continue
        for rx, src, fixed, pts in EVIDENCE_RULES:
            m = rx.match(part)
            if m:
                g = m.groupdict()
                item = {"src": src, "result": fixed or g["result"]}
                if g.get("year"):
                    item["year"] = int(g["year"])
                if g.get("rank"):
                    item["rank"] = int(g["rank"])
                if g.get("langs"):
                    item["langs"] = int(g["langs"])
                items.append(item)
                if g.get("langs"):
                    points += next(p for least, p in WIKI_POINTS if item["langs"] >= least)
                else:
                    points += RANKED_AWU if g.get("rank") else pts[item["result"]]
                break
        else:
            report.warnings.append(f"{where}: evidence {part!r} is not one the build knows, so it scores nothing.")
    return items, readers, min(points, PRIZE_CAP)


def readers_points(readers: dict | None) -> float:
    """-1 to +3: how well readers rate it (-1 to +1.5) and how many rated it (up to +1.5)."""
    if not readers or readers["count"] < MIN_READERS:
        return 0.0
    quality = max(-1.0, min(1.5, (readers["avg"] - 3.6) * 2.5))
    return quality + min(math.log10(readers["count"]), 3) * 0.5


def popularity_points(rank: int | None) -> float:
    if not rank or rank < 1:
        return 0.0
    return next((p for most, p in POPULARITY_POINTS if rank <= most), 0.0)


def recommend(wishes: list[Wish], rows: list[Book], report: Report, enrichment: dict | None = None) -> dict[int, dict]:
    """Score each wish out of 10 and number the ones still wanted in buying order:
    High, then Medium, then Low; within each, the higher score first."""
    library_writers = list({p.key: p for b in rows for p in writers(b.author)}.values())
    out = {}
    for w in wishes:
        evidence, readers, prizes = parse_evidence(w.why, f"{WISHLIST_SHEET} row {w.row}, column I", report)
        mine = writers(w.author)
        fit = 1.0 if any(same_writer(a, b) for a in mine for b in library_writers) else 0.0
        entry = store_entry(w, enrichment or {})
        rank = entry.get("rank") if isinstance(entry.get("rank"), int) else None
        popularity = popularity_points(rank)
        points = {"prizes": round(prizes, 1), "readers": round(readers_points(readers), 1), "fit": fit,
                  "popularity": popularity}
        total = prizes + readers_points(readers) + fit + popularity
        rec = {"score": round(max(0.0, min(10.0, total)), 1), "points": points}
        if evidence:
            rec["evidence"] = evidence
        if readers and readers["count"] >= MIN_READERS:
            rec["readers"] = readers
        if popularity:
            checked = entry.get("rankChecked") or entry.get("checked")
            rec["popular"] = {"rank": rank, **({"checked": checked} if checked else {})}
        out[w.row] = rec
    return out


def published_books(rows: list[Book], exclude_unconfirmed: bool = True) -> list[tuple[Book, str]]:
    """The catalogue rows the site lists, in shelf order, each with its id: a hash of
    the title, author and volume, plus which copy it is. scripts/isbn_scans.py uses
    this too, to find the row a scan from the site's shelf scan belongs to."""
    published = [b for b in rows if b.shelf != UNCONFIRMED] if exclude_unconfirmed else list(rows)
    published.sort(key=shelf_sort_key)
    seen: Counter = Counter()
    out = []
    for b in published:
        base = (normalize(b.title), normalize(b.author), b.vol)
        seen[base] += 1
        out.append((b, short_id(*base, str(seen[base]))))
    return out


def build(xlsx_path: Path, config: dict, enrichment: dict | None = None) -> tuple[dict, dict, Report]:
    import openpyxl  # imported here so the normalization tests run without it

    config = {**DEFAULT_CONFIG, **config}
    enrichment = read_enrichment() if enrichment is None else enrichment
    report = Report()
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        rows = read_catalogue(wb, report)
        wishes = read_wishlist(wb, report)
    finally:
        wb.close()
    if report.errors:
        raise BuildError(report.errors)

    # Books -------------------------------------------------------------------
    split = split_volumes(rows)
    books = []
    for b, book_id in published_books(rows, config["excludeUnconfirmed"]):
        record = {"id": book_id, "title": b.title}
        for field in ("author", "vol", "publisher", "category"):
            if getattr(b, field):
                record[field] = getattr(b, field)
        record["lang"] = language(b.category, b.title)
        if config["showShelves"]:
            record["shelf"] = {OFF_SHELF: "desk", UNCONFIRMED: "unconfirmed"}.get(b.shelf, b.shelf)
        record["key"] = normalize(f"{b.title} {b.author}")
        record.update(extra_details(b, enrichment, config, split))
        if config["showReadStatus"] and b.read:
            record["read"] = True
        books.append(record)

    # Wishlist ----------------------------------------------------------------
    owned_index = [(title_words(b.title), surnames(b.author)) for b in rows]
    recs = recommend(wishes, rows, report, enrichment)
    items, disagreements = [], []
    for w in wishes:
        owned = owns(w, owned_index)
        if w.sheet_says_owned is not None and w.sheet_says_owned != owned:
            disagreements.append((w, owned))
        item = {"id": short_id(normalize(w.title), str(w.row)), "title": w.title}
        if w.author:
            item["author"] = w.author
        if w.publisher:
            item["publisher"] = w.publisher
        item["key"] = normalize(f"{w.title} {w.author}")
        item["priority"] = w.priority.lower()
        if config["showWishlistPrices"] and w.price is not None:
            item["price"] = w.price
        item.update(wish_store_details(w, enrichment, config))
        item.update(wish_weight(w, enrichment))
        item.update(recs[w.row])
        wiki = enrichment.get("wikipedia", {}).get(lookup_key(w.title, w.author)) or {}
        if wiki.get("text") and wiki.get("url"):
            item["about"] = {"text": clean_excerpt(wiki["text"]), "url": wiki["url"], "title": wiki.get("page") or wiki.get("title", ""),
                             "lang": wiki.get("lang", "ar")}
        if w.bought:
            item["bought"] = True
        if owned:
            item["owned"] = True
        if w.fair:
            item["fair"] = w.fair
        items.append(item)

    # A wish with no page count anywhere weighs what a typical wish does: the middle of the others.
    known = sorted(i["weight"]["grams"] for i in items if "weight" in i)
    typical = known[len(known) // 2] if known else None
    if typical:
        for item in items:
            item.setdefault("weight", {"grams": typical, "basis": "typical"})

    # Each stop of the fair route is one stand.
    stop_stand = {}
    for w in wishes:
        if w.fair and "stop" in w.fair:
            first = stop_stand.setdefault(w.fair["stop"], w.fair["stand"])
            if first != w.fair["stand"]:
                report.warnings.append(f"{WISHLIST_SHEET} row {w.row}: fair stop {w.fair['stop']} is stand {first} "
                                       f"in another row, not {w.fair['stand']}.")

    # Buying order: only what is still wanted gets a number.
    rank = {p.lower(): i for i, p in enumerate(PRIORITIES)}
    wanted = [i for i in items if not i.get("bought") and not i.get("owned")]
    wanted.sort(key=lambda i: (rank[i["priority"]], -i["score"], i["key"]))
    for n, item in enumerate(wanted, 1):
        item["order"] = n

    today = dt.date.today().isoformat()
    books_doc = {"updated": today, "count": len(books), "books": books}
    wishlist_doc = {"updated": today, "count": len(items), "items": items}

    problems = audit(books_doc, wishlist_doc, config, rows)
    if problems:
        raise BuildError(["The privacy audit failed, so nothing was written:"] + problems)

    # Summary -----------------------------------------------------------------
    unconfirmed = sum(b.shelf == UNCONFIRMED for b in rows)
    desk = sum(b.shelf == OFF_SHELF for b in rows)
    authors = {a.strip() for b in rows for a in re.split("[،,]", b.author) if a.strip()}
    report.lines += [
        f"Catalogue: {len(rows)} rows -> {len(books)} books published "
        f"({unconfirmed} Unconfirmed left out, {desk} on the desk stack).",
        f"  {len({b.category for b in rows if b.category})} categories "
        f"({sum(not b.category for b in rows)} rows uncategorised), "
        f"{len(authors)} author names, {len({b.publisher for b in rows if b.publisher})} publishers.",
        f"  Extra details: {sum('rating' in b for b in books)} books with a rating, "
        f"{sum('cover' in b for b in books)} with a cover, {sum('pages' in b for b in books)} with a page count, "
        f"{sum('isbn' in b for b in books)} with an ISBN, {sum('price' in b for b in books)} with a price, "
        f"{sum('store' in b for b in books)} linked to Neel wa Furat, "
        f"{sum('about' in b for b in books)} with a Wikipedia excerpt. "
        f"{sum(b.read for b in rows)} marked as read.",
        f"Wishlist: {len(items)} items, {sum(w.bought for w in wishes)} bought, "
        f"{sum('owned' in i for i in items)} already in the library; "
        f"{sum('evidence' in i for i in items)} with prize or list evidence, {sum('readers' in i for i in items)} "
        f"with readers' ratings, {sum('about' in i for i in items)} with a Wikipedia excerpt.",
    ]
    if typical:
        to_buy = [i for i in items if not i.get("bought") and not i.get("owned")]
        bases = Counter(i["weight"]["basis"] for i in items)
        report.lines.append(
            f"  Weight: about {sum(i['weight']['grams'] for i in to_buy) / 1000:.0f} kg still to buy; "
            f"{bases['edition']} wishes weighed from their edition's page count, {bases['otherEdition']} "
            f"from another edition's, {bases['typical']} at a typical {typical} g.")
    if any("fair" in i for i in items):
        report.lines.append(
            f"  Fair route: {sum('stop' in i.get('fair', {}) for i in items)} wishes at {len(stop_stand)} stops, "
            f"{sum('absent' in i.get('fair', {}) for i in items)} not at the fair.")
    for w, owned in disagreements:
        report.lines.append(
            f"  Row {w.row} {w.title!r}: the Sheet says {'already own' if w.sheet_says_owned else 'new'}, "
            f"the site says {'already own' if owned else 'new'}."
        )
    return books_doc, wishlist_doc, report


# --- Privacy audit ------------------------------------------------------------

def audit(books_doc: dict, wishlist_doc: dict, config: dict, rows: list[Book] | None = None) -> list[str]:
    """Check published data against CLAUDE.md's privacy defaults. Returns problems."""
    config = {**DEFAULT_CONFIG, **config}
    problems = []
    for record in books_doc.get("books", []):
        extra = set(record) - BOOK_FIELDS
        if extra:
            problems.append(f"Book {record.get('title')!r} has unpublishable fields: {sorted(extra)}")
        shelf = record.get("shelf")
        if shelf is not None and shelf != "desk" and not SHELF_RE.match(shelf):
            if not (shelf == "unconfirmed" and not config["excludeUnconfirmed"]):
                problems.append(f"Book {record.get('title')!r} has shelf {shelf!r}")
        if shelf is not None and not config["showShelves"]:
            problems.append("Shelf codes are published although showShelves is false")
        if "cover" in record and not record["cover"].startswith(COVER_HOSTS):
            problems.append(f"Book {record.get('title')!r} has a cover from an unexpected place: {record['cover']}")
        if "store" in record and not NWF_LINK.match(record["store"]):
            problems.append(f"Book {record.get('title')!r} links to an unexpected store page: {record['store']}")
        if "price" in record and not config["showRetailPrices"]:
            problems.append("Retail prices are published although showRetailPrices is false")
        if "isbn" in record and not valid_isbn(record["isbn"]):
            problems.append(f"Book {record.get('title')!r} has an invalid ISBN: {record['isbn']}")
        if "price" in record and "currency" not in record:
            problems.append(f"Book {record.get('title')!r} has a price with no currency")
        if "read" in record and not config["showReadStatus"]:
            problems.append("Read status is published although showReadStatus is false")
        about = record.get("about")
        if about is not None:
            if not isinstance(about, dict) or set(about) - ABOUT_FIELDS:
                problems.append(f"Book {record.get('title')!r} has an unexpected description: {about!r}")
            elif not str(about.get("url", "")).startswith(WIKIPEDIA):
                problems.append(f"Book {record.get('title')!r} has a description that is not from Wikipedia")
            elif len(about.get("text", "")) > ABOUT_MAX:
                problems.append(f"Book {record.get('title')!r} has a description longer than an excerpt")
    for item in wishlist_doc.get("items", []):
        extra = set(item) - WISH_FIELDS
        if extra:
            problems.append(f"Wishlist item {item.get('title')!r} has unpublishable fields: {sorted(extra)}")
        if ("price" in item or "storePrice" in item) and not config["showWishlistPrices"]:
            problems.append("Wishlist prices are published although showWishlistPrices is false")
        if "cover" in item and not item["cover"].startswith(COVER_HOSTS):
            problems.append(f"Wishlist item {item.get('title')!r} has a cover from an unexpected place: {item['cover']}")
        if "store" in item and not NWF_LINK.match(item["store"]):
            problems.append(f"Wishlist item {item.get('title')!r} links to an unexpected store page: {item['store']}")
        about = item.get("about")
        if about is not None and (not isinstance(about, dict) or set(about) - ABOUT_FIELDS
                                  or not str(about.get("url", "")).startswith(WIKIPEDIA)
                                  or len(about.get("text", "")) > ABOUT_MAX):
            problems.append(f"Wishlist item {item.get('title')!r} has an unexpected description")
        for ev in item.get("evidence", []):
            if not isinstance(ev, dict) or set(ev) - EVIDENCE_FIELDS:
                problems.append(f"Wishlist item {item.get('title')!r} has unexpected evidence: {ev!r}")
        if set(item.get("readers") or {}) - READERS_FIELDS or set(item.get("points") or {}) - POINTS_FIELDS:
            problems.append(f"Wishlist item {item.get('title')!r} has unexpected rating fields")
        pop = item.get("popular")
        if pop is not None and (not isinstance(pop, dict) or set(pop) - POPULAR_FIELDS or not isinstance(pop.get("rank"), int)):
            problems.append(f"Wishlist item {item.get('title')!r} has an unexpected popularity rank: {pop!r}")
        if "isbn" in item and not valid_isbn(str(item["isbn"])):
            problems.append(f"Wishlist item {item.get('title')!r} has an invalid ISBN: {item['isbn']}")
        wt = item.get("weight")
        if wt is not None and not (isinstance(wt, dict) and not set(wt) - WEIGHT_FIELDS
                                   and isinstance(wt.get("grams"), int) and 0 < wt["grams"] < 200_000
                                   and wt.get("basis") in WEIGHT_BASES):
            problems.append(f"Wishlist item {item.get('title')!r} has an unexpected weight: {wt!r}")
        if NOT_A_PUBLISHER.search(item.get("publisher", "")):
            problems.append(f"Wishlist item {item.get('title')!r} publishes a remark as its publisher")
        av = item.get("availability")
        if av is not None and (not isinstance(av, dict) or set(av) - AVAILABILITY_FIELDS
                               or av.get("status") not in STORE_STATUSES):
            problems.append(f"Wishlist item {item.get('title')!r} has an unknown availability: {av!r}")
        sp = item.get("storePrice")
        if sp is not None and (not isinstance(sp, dict) or set(sp) - STORE_PRICE_FIELDS or "currency" not in sp):
            problems.append(f"Wishlist item {item.get('title')!r} has an unexpected store price: {sp!r}")
        fair = item.get("fair")
        if fair is not None and not (isinstance(fair, dict) and not set(fair) - FAIR_FIELDS and (
                fair == {"absent": True}
                or (isinstance(fair.get("stop"), int) and isinstance(fair.get("hall"), int)
                    and FAIR_CODE.match(str(fair.get("stand", ""))) and "absent" not in fair))):
            problems.append(f"Wishlist item {item.get('title')!r} has an unexpected fair stand: {fair!r}")
    if rows is not None:
        expected = sum(b.shelf != UNCONFIRMED for b in rows) if config["excludeUnconfirmed"] else len(rows)
        if books_doc["count"] != expected or len(books_doc["books"]) != expected:
            problems.append(f"Expected {expected} published books, got {len(books_doc['books'])}")
        # A Wikipedia excerpt may happen to quote a note (a series name, say). It comes
        # from Wikipedia, not from the Notes column, and is checked above, so it is
        # left out of this search.
        books = [{**r, "about": {**r["about"], "text": ""}} if isinstance(r.get("about"), dict) else r
                 for r in books_doc["books"]]
        text = json.dumps([{**books_doc, "books": books}, wishlist_doc], ensure_ascii=False)
        for b in rows:
            if len(b.notes) >= 12 and b.notes in text:
                problems.append(f"The Notes of Catalogue row {b.row} appear in the output")
    return problems


# --- Writing ------------------------------------------------------------------

def dump(doc: dict, list_key: str) -> str:
    """Compact JSON with one record per line, so commits show readable diffs."""
    head = {k: v for k, v in doc.items() if k != list_key}
    lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in doc[list_key]]
    opening = json.dumps(head, ensure_ascii=False, separators=(",", ":"))[:-1]
    return opening + f',"{list_key}":[\n' + ",\n".join(lines) + "\n]}\n"


def write(path: Path, text: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    raw = len(text.encode("utf-8"))
    return f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path} " \
           f"({raw / 1024:.0f} KB, {len(gzip.compress(text.encode('utf-8'))) / 1024:.0f} KB gzipped)"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build site/data/*.json from the catalogue export.")
    parser.add_argument("xlsx", nargs="?", type=Path, default=DEFAULT_XLSX)
    parser.add_argument("--site", type=Path, default=SITE_DIR, help="the site folder (default: site/)")
    args = parser.parse_args(argv)

    if not args.xlsx.exists():
        print(f"Can't find {args.xlsx}.\nDownload the Sheet as .xlsx and save it there.", file=sys.stderr)
        return 2
    config = load_json(args.site / "config.json")
    try:
        books_doc, wishlist_doc, report = build(args.xlsx, config)
    except BuildError as e:
        print("Build stopped:", file=sys.stderr)
        for p in e.problems:
            print(f"  - {p}", file=sys.stderr)
        return 1

    report.warnings += check_fair_stands(wishlist_doc["items"], load_json(args.site / "data" / "fair.json"))
    labels = load_json(args.site / "categories.json")
    for category in sorted({b.get("category", "") for b in books_doc["books"]} - set(labels)):
        report.warnings.append(f"Category {category!r} has no label in site/categories.json yet.")

    written = [
        write(args.site / "data" / "books.json", dump(books_doc, "books")),
        write(args.site / "data" / "wishlist.json", dump(wishlist_doc, "items")),
    ]
    print("\n".join(report.lines))
    for w in report.warnings:
        print(f"Warning: {w}")
    print("Wrote " + " and ".join(written) + ".")
    print("Privacy audit passed: no Notes, no prices paid, no Unconfirmed rows.")
    if not (ENRICHMENT_DIR / "openlibrary.json").exists():
        print("No extra details yet: run scripts/enrich.py openlibrary to add ratings, covers and page counts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
