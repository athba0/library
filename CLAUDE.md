# Nasser's Home Library — website project

A static website, hosted on GitHub Pages, where friends and family can browse
Nasser's home library. Most of the books are in Arabic. Visitors can search,
filter and see where a book sits on the shelves. The site also shows a gift and
book-fair wishlist.

Read `docs/SITE_SPEC.md` for what to build. This file covers the data and the
house rules.

## Source of truth

- The catalogue is kept in a Claude Sheet (claude.ai artifact "Home library
  catalogue"). Nasser exports it as **`data/library.xlsx`**, which holds two
  sheets: `Catalogue` and `Wishlist`.
- Never edit `data/library.xlsx` by hand in this repo. Every change is made in
  the Sheet and then exported again. The build script turns the xlsx into JSON.
- **The xlsx is never committed** (decided 13 Dec 2026). The repo is public on the
  free plan, and the xlsx holds Notes, wishlist prices and spending. `.gitignore`
  blocks it. `scripts/build_data.py` runs on Nasser's Mac and only the cleaned
  `site/data/*.json` is committed. GitHub Actions runs the tests and deploys `site/`.
- Snapshot as of 13 Dec 2026:
  - 1,527 catalogue rows, 793 distinct authors, 143 publishers and 32 categories.
  - 30 rows have no category (filled on 21 Dec 2026, see «Catalogue clean-up» below).
  - 158 rows carry a duplicate note.
  - 103 wishlist rows (500 from 14 Dec 2026, 660 on 21 Dec 2026 and 655 once five repeats were
    deleted the same day, see below).
- Export of 21 Dec 2026, 20:03 (the site was built from it the same evening): 1,531 catalogue
  rows, 655 wishes (5 ticked Bought, «Still to buy» 650, «Estimated total» 337,839 EGP), and the
  sheets «Fair picks», «Quick check» and «Dropdown options», which the build ignores.
- Export of 24 Dec 2026, 06:08: the same rows and totals. Only the fair columns differ (see 23 Dec 2026
  under «Wishlist sheet»).

## Catalogue sheet (`Catalogue`)

Catalogue clean-up (21 Dec 2026, Nasser asked for the pending items to be finished):
- Titles: row 471 «تحت السحابة الفطرية» (the part after the colon repeated the author), row 1026
  «أغنية من أجل ليا» (was «ليبا»; publisher تنمية للنشر والتوزيع added with `⚠ Check publisher`), row
  1527 «نجيب محفوظ من البداية» (its first word had been unreadable).
- Four anthologies whose Author held the translator (rows 1168, 1219, 1432, 1433) now read
  «مجموعة مؤلفين», with the credit («ترجمة واختيار: علا ديوب» and so on) moved to Notes, as row 244 does.
- The 30 rows with no category got one, from the categories of aseeralkotb's listing (the local dump)
  and the book itself; the seven least certain (224, 333, 388, 514, 686, 700, 837) carry
  `⚠ Check category` in Notes.

Row 1 is the header. Data starts at row 2, one book (one physical volume) per row.

| Col | Header | Notes |
|---|---|---|
| A | Title | Arabic or English. Some are bilingual, written `عربي / English`. One placeholder starts with `[...]` (its first word is unreadable). |
| B | Author | May be blank. Several authors are separated by `، ` (Arabic comma). Some names start with titles such as `د.` or `أ.د.`. |
| C | Vol. | Usually blank or an integer. For Mustafa Mahmoud books it is the **series number**, not a volume. One row holds the text `2, 3, 4`. |
| D | Publisher | May be blank. Arabic or Latin script. |
| E | Category | See the list below. 30 rows are blank. |
| F | Shelf | `cabinet-shelf`, e.g. `3-5`. Special values: `Off-shelf (desk stack)` and `Unconfirmed` (ordered but not yet found on a shelf). |
| G | Notes | Free text. Starts with `⚠ Duplicate…` / `⚠ Check…` for flags. Some notes are translator credits (`ترجمة …`) or remarks such as "From 2024 عصير الكتب order". |
| H | Search key | Hidden spill formula. **Ignore it** and recompute it in the build script (see Search). |
| I | Read | Checkbox, added 13 Dec 2026. Ticked = Nasser has read it. Optional in the build: an export without it still works. |
| J | ISBN | Added 18 Dec 2026 for ISBNs Nasser types in himself (first: row 7, «ألف عالم وعالم»). Optional in the build. The Sheet stores an all-digit ISBN as a number; `sheet_isbn()` turns it back into text and restores an ISBN-10's leading zero. One with a wrong check digit is a warning and is left out. A Sheet ISBN wins over every looked-up ISBN, and `scripts/aseeralkotb.py` matches it directly (cover, page count) even without a publisher. On 18 Dec 2026 364 ISBNs were written here from the audit reports (see «Title and author over edition»). |

Shelf scan (20 Dec 2026, Nasser asked for it): the site's `#/isbn` page (linked from each
shelf, not in the menu) queues a shelf's books in shelf order and reads each one's barcode
with the phone's camera, «تخطَّ» for a book with none; the queue can run on to the next
shelf. Books that have an ISBN are scanned too (his copy's own ISBN beats a looked-up one);
a switch limits the queue to books with none. The scans stay in his browser until he copies,
shares or downloads them (text starting `library-isbn-scans 1`). When he sends them:

1. Save the text and run `.venv/bin/python scripts/isbn_scans.py scans.tsv --plan plan.json`.
   It finds each row (by the site's book id, `published_books()`; else by title and shelf),
   checks the ISBN, and looks it up in aseeralkotb's index and the store and Open Library
   caches. «Write»: a source lists it under the same title, or no source knows it. «Hold»:
   a source names another title, one ISBN went to two titles, column J gives it to another
   row, or no row was found. Show him the held ones; do not write them unasked.
2. Write the plan's ISBNs into column J with the Sheet connector (a looked-up ISBN the
   site showed is replaced by the scanned one; the report says which).
3. He exports the Sheet; rebuild and push as usual.

### Shelf system

- Cabinets **1, 2, 3, 4, 5, 7, 8 and 9** hold books, 7 shelves each. Shelf 1 is the **top** shelf.
- Cabinet 6 holds DVDs and is not catalogued.
- Within a shelf, rows are in physical order, left to right. Across shelves they are
  not: the Sheet runs cabinets 2, 3, 1, 9, 8, 7, 5, 4, lists cabinets 9, 8, 7, 5 and 4
  bottom shelf first, and new books are appended at the end. So "shelf order" (the
  default sort, and the order of `books.json`) is: cabinet number, then shelf 1→7,
  then the Sheet's row order. Desk-stack books come last.
- Printed labels on the cabinets use the same `cabinet-shelf` codes.

### Categories in use (count)

```
رواية مترجمة 423 · رواية 189 · فكر 144 · أدب 85 · سيرة 78 · English non-fiction 68 · تاريخ 67
English classics 67 · دين 61 · تنمية ذاتية 37 · فلسفة 31 · English fiction 29 · أدب مترجم 25
علم نفس 24 · English readers 22 · قصص 21 · ثقافة عامة 18 · شعر 18 · إدارة 14 · مسرح 13 · لغة 12
نقد أدبي 9 · أطفال 9 · قانون 7 · رسائل 6 · رحلات 6 · صحة 3 · Engineering 3 · علوم 3 · مانغا 3
اقتصاد 1 · فنون 1
```

- Derive **language** as follows: `English` if the category starts with `English`
  or is `Engineering`, otherwise `Arabic`.
- Show categories with bilingual labels (e.g. `رواية مترجمة · Translated fiction`).
  Keep the mapping in one file.

## Wishlist sheet (`Wishlist`)

Row numbers: on 21 Dec 2026 five repeated rows were deleted (354, 645, 647, 650 and 652, see
below). Row numbers in these notes written before then are the old ones: every row after 354 is
now one row higher up (row 505 is now 504), and rows after 645 up to five higher (664 is now 659).

- Rows 1–3 are summary cells and a note. **Row 4 is the header** and data starts at row 5.
- Columns: `Title`, `Author`, `Publisher`, `Priority` (High/Medium/Low),
  `Max price (EGP)`, `Already own?` (formula: `⚠ Already own` or `New`),
  `Bought` (checkbox TRUE/FALSE) and `Price paid (EGP)`.
- Prices are estimated Egyptian retail prices for late 2026. Expect about 20% off
  at the Cairo International Book Fair (20 Jan – 2 Feb 2027). 1 QAR ≈ 14.8 EGP.
- Column I, `Why recommended` (added 14 Dec 2026), names the outside evidence for each
  row, `; `-separated, in fixed wordings (`Arabic Booker 2017 winner`, `BBC Big Read`,
  `Open Library readers 4.1/5 (83 ratings)`). The original 103 rows got theirs on
  15 Dec 2026 from the same sources; 51 of them have none (Sheet rows 7–107; the site's
  line for them said «اختير يدوياً» until 20 Dec 2026, when Nasser said he picked none by
  hand, and now says only that no evidence was found). The build parses it
  (`EVIDENCE_RULES` in `build_data.py`) and publishes it as structured evidence; a
  wording it does not know is a warning and scores nothing.
- Columns J–N (added 19 Dec 2026, at Nasser's request) hold each wish on Neel wa Furat:
  `Neel wa Furat` (link), `Store price (QAR)`, `Availability`, `Store edition` and `Checked`.
  Each link is the words «Open ↗» over the book's page, in the `&search=books` form (rewritten
  19 Dec 2026: the bare form opens a server error).
  Claude wrote them from the store lookup (`enrich.py neelwafurat --wishlist --refresh`), plus
  39 wishes found by hand under other titles or spellings (the cache cannot keep those:
  its match rules would drop them on the next run). Where the wished edition is sold out,
  they name an edition from another publisher that is in stock (title and author over
  edition). The build ignores these columns; they are a shopping list, not site data.
  On 24 Dec 2026 50 rows were corrected (revision 119): 46 had linked to an e-book or an
  audiobook (see «Printed listings only» below), row 272 to another book by its author, and
  rows 131, 357 and 519 are sets sold in volumes, whose price is now that of the whole set.
- Columns O–P (added 19 Dec 2026, at Nasser's request) place each wish at the Cairo book fair:
  `Fair stand` («L3 · Hall 3», with «other edition: …» or «ask first» where that applies,
  «Not at the fair», or «Already own») and `Fair stop`, the stop number in walking order
  (sort by it to walk the fair). They come from the fair's hall lists and maps of 16 Dec 2026
  (a stand's code is the list's section letter and row number; a «••» row shares the stand
  above it) and first fed a private artifact page, «مسار معرض الكتاب».
- The site's Book fair page (`#/fair`, added 19 Dec 2026 at Nasser's request) is drawn from
  these two columns. `read_fair()` turns them into each wish's `fair` field
  (`{stop, stand, hall, edition?, ask?}`, or `{absent: true}`); a value it cannot read is a
  warning and leaves the book off the route. `site/data/fair.json` (the hall maps' crops,
  entrances and every stand's rectangle, in the PDFs' points, plus hand-checked names: the
  PDFs garble «لا», so names are typed in `names.py`) and `site/fair/hall*.jpg` are made by
  `data/enrichment/fair/make_fair_map.py` (gitignored, needs PyMuPDF and the map PDF). The
  build warns when a stand is not on those maps. New maps from the fair: rerun that folder's
  scripts, then update the Sheet's columns.
- The Sheet's «Fair picks» sheet (added 19 Dec 2026, Nasser asked for recommendations per
  exhibiting publisher, with a rating and reasons) lists 99 books that are neither owned nor
  wished, each at the fair stand of a publisher with an edition. Evidence: the leftovers of the
  14 Dec research pool and Arabic Booker longlists and shortlists 2009–2022 from Arabic Wikipedia's
  page for each year; editions from Neel wa Furat and aseeralkotb's data. «Why recommended»
  uses column I's wording and the rating is `recommend()`'s score, except that the author point
  needed the same full name (the build's rule was looser until 20 Dec 2026). aseeralkotb's
  ratings were not used: most books with 10 or more readers show exactly 4. The build ignores
  this sheet. Working files: `data/enrichment/fair/picks/`.
- Three original rows (105–107) hold a remark about a 2024 order in the Publisher
  column. `NOT_A_PUBLISHER` keeps such remarks off the site and the audit rejects them.

- Nasser asked (14 Dec 2026) for the list to grow from 103 to 500 rows, picked from
  what is "really recommended and highly rated online". Claude's 397 rows (Sheet rows
  108–504) rest on outside evidence only:
  - prizes and best-book lists, read from Wikipedia: the Arabic Booker (winners,
    shortlists and, to fill the last places, longlists), Katara, Sheikh Zayed and
    Naguib Mahfouz Medal winners, the Arab Writers Union's 105 best Arabic novels, the
    Bokklubben World Library, Le Monde's 100, the BBC Big Read, the Modern Library top
    ten, and Booker, International Booker, Pulitzer and Baillie Gifford winners and
    shortlists;
  - readers' ratings from Open Library (average and count), plus its most-rated books.
    Arabic books have no open rating source: Goodreads may not be scraped, the Goodreads
    datasets are for ISBNs only, and abjjad.com's robots.txt disallows its search.
  Each source adds points (a win more than a shortlist); ties go to authors Nasser
  already collects. Each row is a work the catalogue does not hold (checked by title
  and author, then by eye for other translations' titles) and was found on Neel wa
  Furat, so an Arabic edition is in print. The Publisher column names that edition.
  The price is the store's QAR price × the ratio the older rows show (about 6 for
  Egyptian publishers, 14 for Lebanese and Gulf ones), rounded. Priority: about 22%
  High, 52% Medium, 26% Low, ranked separately for Arabic and translated books.
  Titles that the Sheet's substring check would take for an owned book carry the
  author in brackets, as the older rows do («الورم (إبراهيم الكوني)»). The working
  files (candidates, store lookups, scripts) are in `data/enrichment/wishlist/`
  (gitignored).

- 21 Dec 2026: Nasser asked for more recommendations from the Booker prizes of the past 40 years
  (winners, shortlists and longlists) and from classic and famous Arabic literature, then said
  "Add all of them". Sheet rows 505–644 (140 rows) hold them: Booker and International Booker
  winners, shortlists and longlists; the Arabic Booker shortlists and longlists of 2025 and 2026
  (missing from the 14 Dec research) and older longlist books still in print; the Arab Writers
  Union novels not yet owned or wished; and heritage works and poetry. Each was checked against
  the catalogue by title and author and against the Wishlist and Fair picks. The Booker lists come
  from English Wikipedia's lists (cached 14 Dec), the Arab Writers Union ranks from arablit.org/top-105.
  Evidence wordings now carry the year for the Booker prizes (`Booker Prize 1987 winner`,
  `International Booker Prize 2016 longlist`; the older rows have none and still parse), and the
  heritage rows, which no prize covers, use `Wikipedia articles in 25 languages` (Wikidata sitelinks
  of the work) or `Wikipedia articles on the poet in 35 languages` for a poet's collected poems.
  Price, priority (split again for Arabic and translated) and the bracketed author for titles the
  Sheet's own check would take for owned books follow the 14 Dec rules. Two books are not on the
  store's site (`Not found`: «الفردوس», «أصل الأنواع»); multi-volume heritage sets carry high
  estimates (الأغاني about 10,600 EGP). The fair route was re-run with them (`build_route.py`;
  99 stops): every older row kept its stand, but 400 stop numbers moved, so column P and the Fair
  picks sheet's «Route stop» were rewritten, and names for the new stands were added to `names.py`
  and `site/data/fair.json` (`fair/fair_cols.csv` now holds all 640 rows). Working files:
  `data/enrichment/wishlist/booker/` (gitignored).
- The same day ten older rows' column I was corrected (the 14 Dec list reader called every
  non-winning Booker book a shortlist): eight were longlisted only (rows 170, 171, 256, 462, 463,
  472, 474, 477), and «رحالة» and «قلق الأمسيات» counted both a shortlist and the win.
- Also on 21 Dec 2026 Nasser asked for a private Sheet of every Arabic Booker book (2008 to the
  2027 longlist announced 15 Dec 2026) and the Booker books that exist in Arabic, in print or not
  (claude.ai Sheet «Arabic Booker 2008–2027 and Booker books in Arabic», built from Arabic
  Wikipedia's lists, the prize's own pages for 2025–2027 and the store; working files in
  `data/enrichment/wishlist/arabic/`, gitignored). He then had the in-stock ones that were on no
  list added: Sheet rows 645–664, 19 Arabic Booker books (`Arabic Booker 2027 longlist` and so on)
  and «المتسولة» (`Booker Prize 1980 shortlist`; its edition, مؤسسة يسطرون at stand T6, is sold out
  on the store, so columns J–M name Hindawi's). The 2027 books' Arabic titles came from searching
  the store by author, since the prize had published only English titles. Same price and priority
  rules; the route gained stop T6 (100 stops; 9 stop numbers in Hall 6 moved), and its name is in
  `names.py` and `site/data/fair.json` (`fair/fair_cols.csv` now holds all 660 rows). Two catalogue
  titles were corrected to the books' printed spelling: row 238 «مقامرة على شرف الليدي ميتسي» (was
  «مغامرة…») and row 1430 «خاتم سليمى» (was «خاتم سلمى»). Working files: `wishlist/arabic/add20/`.
- Price bug found the same day: `egyptian()` in `wishlist/scripts/pick_fns.py` normalized the
  publisher but not its own keys, so every key holding «ال» (الشروق, العين, الكرمة, الهلال, المصرية
  اللبنانية, عصير الكتب…) never matched and those Egyptian books were priced at the Lebanese
  ratio (× 14.2 instead of × 6.2). It now compares whole normalized words (so الأهلية, which is
  Jordanian, does not match الهلال). The 26 such rows among 505–644 were re-priced in the Sheet.
- Nasser then had the 14 Dec rows re-priced too (21 Dec 2026). A publisher's name proved a poor
  test: «دار الشروق للنشر والتوزيع» is also a publisher in Amman, «دار ومكتبة الهلال» is in Beirut,
  أثر is Saudi, and many Egyptian houses were missing from the list. Neel wa Furat's item ids say
  where the store stocks a book (`egb…` Egypt, `lbb…` Lebanon, `sab…`, `aeb…`), so the test is now
  the wished edition's own listing (`egypt_listing()` in `pick_fns.py`; for a sold-out wished
  edition, its own listing in the store cache, not the other edition in column K). Rows whose
  publisher is plainly Egyptian and whose listing is `egb` were set to that listing's price × 6.2:
  70 rows (69 of 108–504, plus 614 «جرافيت»), and row 642 «الشوقيات» (Beirut) went back to 700,
  which the first fix had lowered. «Estimated total» went from 360,669 to 342,879. Nasser then
  had the rest done too: 18 rows of 108–504 and row 576 that the store stocks from Egypt but whose
  publisher is not known to be Egyptian (دار الألف كتاب, إبهار and others; صفحة سبعة is Saudi and
  القلم العربي Syrian) went to × 6.2 (9,650 → 4,280 EGP), and the seven أثر rows (206, 412, 510,
  512, 547, 558, 629), priced at the Egyptian ratio although أثر is Saudi, went to × 14.2
  (2,270 → 5,400). «Estimated total»: 340,639. Lists: `wishlist/arabic/add20/old_fix_plan.json`
  and `fix_round2.json`.
- 24 Dec 2026: Nasser had 26 estimates raised (column E, revision 120). They had been worked out from an e-book's price or one
  volume of a set (rows 131, 357 and 519), or were older guesses below the printed price. Row 115 now follows the edition at
  its stand (B10), since the wished one is sold out. Row 90 stays: the store has no printed listing of its wished edition.
  Published on 25 Dec 2026. His export had not reached this Mac, so the build read a scratch copy of the 24 Dec export with
  column E as it stands in the Sheet (every price compared first; `build_data.py` takes a file's path). `data/library.xlsx` was
  not touched: until a newer export replaces it, a plain build brings the old estimates back.
- Repeats found the same day (while making the Goodreads file), deleted at Nasser's word: rows 645 «أولاد الغيتو - اسمي آدم»,
  647 «الحالة الحرجة للمدعو ك», 650 «دلشاد» and 652 «باهبل…» repeat rows 136, 285, 138 and 387
  (the check before adding them missed them), and row 354 «الوقائع الغريبة في اختفاء سعيد أبي
  النحس المتشائل» (added 14 Dec) is row 35 «المتشائل». The kept rows already held the same or more
  evidence. «Still to buy» went from 660 to 655 and «Estimated total» to 338,059. The fair route was
  re-run (`wishlist/arabic/add20/route4.py`: routes with the old numbers, which `edition_stands.json`
  is keyed by, then renumbers): no stand emptied, so no other row's stand or stop changed; 529 books
  on the route, 121 not at the fair, and the route page took today's prices too. `fair/fair_cols.csv`
  now has 655 rows. The «Arabic Booker» exploration Sheet's «On the Wishlist (row N)» cells were
  renumbered, and the four repeats now name the original rows (136, 285, 138, 386).
- Then Nasser had the pending items finished without being asked about small things (21 Dec 2026):
  - Row 35 «المتشائل» took the deleted row 354's edition: دار الهلال, the store link and columns K–N,
    80 EGP, stand N8.
  - Rows 23, 25, 39, 70 and 73 (موت صغير, دفاتر الوراق, شقة الحرية, الساعة الخامسة والعشرون, مقدمة ابن
    خلدون), all already in the catalogue, were ticked Bought: «Still to buy» 650, «Estimated total»
    337,839.
  - Row 53 «بقايا اليوم» goes to HBKU Press at K2 (Hall 3), which has another translation, «بقايا
    النهار» (`K2 · Hall 3 · other edition: دار جامعة حمد بن خليفة للنشر`). K2 is a new stop, so the
    route has 101 stops and every stop from K2 on moved up by one: column P was rewritten whole, and
    so was «Fair picks»'s Route stop (its three K2 picks now have stop 57). K2's name is in `names.py`
    and `site/data/fair.json`. Script: `wishlist/arabic/add20/route5.py`; `fair/fair_cols.csv` matches.
  - `wishlist/arabic/add20/prefetch.py neelwafurat|wikipedia` looks up the wishes the 19 Dec export
    lacks (rows 504–659 and row 35's new edition), so the first build after the next export finds
    their links, covers and excerpts in the caches.
- 23 Dec 2026: two houses called دار الشروق exhibit, and the fair columns had put both at one stand.
  «دار الشروق للنشر والتوزيع» of Amman is at D10 (Hall 2); B5 (Hall 1) is Cairo's «دار الشروق». Rows 365
  «عندما تشيخ الذئاب», 389 «راكب الريح» and 393 «لا تشبه ذاتها» went to `D10 · Hall 2`. D10 is a new stop
  (30) and B5 keeps its other books, so the route has 102 stops. Hall 2 is walked in another order now
  (D42–D46 near its end), so 395 numbers in column P and 72 in «Fair picks»'s Route stop changed. D10's
  name is in `names.py` and `site/data/fair.json`. Script: `wishlist/arabic/add20/route6.py`;
  `fair/fair_cols.csv` matches. When a publisher is matched to a stand by name, look for a namesake
  among the exhibitors first.


### Recommendation score and buying order (decided 15 Dec 2026)

Nasser asked for the logic behind the recommendations, an order, a rating and a brief.
`recommend()` in `build_data.py` gives each wish a score out of 10, shown with its
breakdown and evidence under «لماذا؟», and the wishlist page explains it under
«كيف اختيرت هذه الكتب، وكيف رُتّبت؟»:

- prizes and lists, at most 6: Arabic Booker winner 3, shortlist 2, longlist 1; Booker,
  International Booker, Pulitzer, Baillie Gifford winner 2.5, shortlist 1.2; Sheikh Zayed
  (literature) 2.5, other Zayed branches 1.5; Katara and the Mahfouz Medal 2; World Library
  2.5; Le Monde, Modern Library, Guardian and the Arab Writers Union 105 2 (3 for a numbered
  top-ten place); BBC Big Read 1.5. These are the weights that picked the 397 added rows.
  Added 21 Dec 2026: a Booker or International Booker longlist 0.6, and for heritage works the
  Wikipedia count (`WIKI_POINTS`: 20 or more languages 2, 10 or more 1.5, 5 or more 1, fewer 0.5);
- readers, −1 to 3, only with 10 or more Open Library ratings:
  clamp((avg − 3.6) × 2.5, −1, 1.5) + 0.5 × min(log10(count), 3);
- popularity at Neel wa Furat, up to 1.5 (added 21 Dec 2026, Nasser asked for it): the store's own
  rank («المرتبة» on a book's page, 1 = its best seller), the best among the work's listings in
  any of its four stores, from the local archive (below). Top 1,000 1.5, top 5,000 1, top 20,000
  0.5 (`POPULARITY_POINTS`). It is sales at one store, not quality, but the one sign of readers
  that Arabic books have. The site shows «رائج في نيل وفرات: المرتبة N» under «لماذا؟» for the
  wishes it scores (`popular: {rank, checked}`). The total is capped at 10. On 21 Dec it moved
  the buying order of nearly every wish;
- fit, 1 point when the catalogue holds another book by the author. "The author" means
  the same person (`writers()` and `same_writer()`, 20 Dec 2026): first names agree (one
  long vowel may stand for another, ميشال / ميشيل, but none may be added, since محمد and
  محمود differ), surnames agree give or take two long vowels (همسون / هامسون), and where
  both names have middle names the shorter one's are all in the longer one (so
  محمد حسنين هيكل is not محمد حسين هيكل). Titles and initials are dropped and a credit
  such as «ترجمة: …» is skipped. `SAME_WRITERS` and `DIFFERENT_WRITERS` hold the
  hand-checked exceptions. Until then the point came from `surnames()`, which drops
  every long vowel and so matched strangers (الأشعري / الشعراوي, ابن سينا / الأسواني):
  161 of the 249 wishes that had the point lost it, and the buying order moved. Nasser
  asked for the fix. `surnames()` is unchanged, since it keys the lookup caches and the
  owned check, where the title must match as well.

The buying order numbers every wish not bought or owned: High, then Medium, then Low,
and within each the higher score first. It is the page's default view. Wishlist books get
a Wikipedia excerpt the same way as catalogue books (`enrich.py wikipedia --wishlist`).
Claude does not write its own summaries: a brief must come from a licensed source.
On 15 Dec 2026 three rows Claude had added turned out to repeat original rows under
another translation's title (الشيخ والبحر, عناقيد الغضب, الناقوس الزجاجي). They were
replaced with the next-ranked Arabic Booker longlist books, and their evidence moved to
the original rows.

## Goodreads import file (21 Dec 2026)

Nasser asked for his books and wishlist in Goodreads' import format (the sample's 14 columns).
`data/enrichment/goodreads/make_goodreads_csv.py` writes it from `data/library.xlsx`, the site's
`books.json` (for looked-up ISBNs) and the store cache (wish ISBNs, same edition only), to
`data/goodreads_import_<date>.csv` (gitignored; 1,369 of its books have an ISBN after the archive run). One line per work: copies and volumes are merged,
a bilingual title keeps the part in the book's language, only the first author is kept, Unconfirmed
rows and wishes already owned or repeated are left out. Exclusive shelf: `read` if ticked in the
Read column, else `to-read` (no book was ticked on 21 Dec); custom shelves `owned` plus the
category's English label (`arabic-fiction`), or `wishlist`. No Notes, prices or stands go in.
Rerun it after a new export. Until then it applies the Sheet changes of 21 Dec 2026 that the 19 Dec
export lacks (title, author, publisher and category fixes, Bought ticks, deleted repeats), each only
while the export still holds the old value.

## Search normalization (must match the Sheet)

Arabic search has to forgive spelling variants. Build a key from `title + " " + author`, then:

1. lowercase;
2. remove tashkeel and tatweel (Unicode range `ً-ْ` and `ـ`);
3. normalize `أ إ آ` → `ا`;
4. normalize `ة` → `ه`;
5. normalize `ى` → `ي`;
6. delete every `ال`.

Apply the same function to the query, then match by substring. The Sheet's
"Already own?" check does exactly this on the title alone. It deletes `ال`
everywhere, not only at the start of a word; keep that crude rule so results match the Sheet.

The function lives twice: `normalize()` in `scripts/build_data.py` and in
`site/js/normalize.js`. Change both together; `tests/normalize_parity.mjs` (run in CI)
fails if they disagree. The site splits the query into words and requires every
word to appear in the key, in any order. That finds everything the Sheet's
substring match finds, plus queries with the words reordered.

The site does not trust the Sheet's "Already own?" column. The build recomputes it:
it strips bracketed remarks such as `(كامو)` from the wishlist title, requires the
title's words to appear as whole words in a catalogue title, and requires the
authors to share a name when both are given. It prints any item where it
disagrees with the Sheet.

## Privacy defaults (public site)

A GitHub Pages site is public on the internet, whatever the repo's visibility.

- **Publish:** title, author, volume, publisher, category, language and shelf code.
- **Do not publish:** Notes (they mention orders and purchases), anything about
  prices paid or money spent, and `Unconfirmed` rows (not physically in the house).
  Nor how many copies of a book are in the house: Nasser had the "2 copies"
  badge removed (14 Dec 2026), and the audit rejects a `copies` field.
- Wishlist: publish title, author, publisher, priority, the evidence from column I, the
  score and buying order computed from it, a Wikipedia excerpt, and whether Neel wa Furat
  has no edition in stock (`availability`). Since 21 Dec 2026 also the wished edition's own
  ISBN and page count (as catalogue books have them) and the store's popularity rank, and each
  wish's estimated weight (`weight: {grams, basis}`, see «Weight estimate» below). Prices are hidden unless Nasser
  turns them on (`config.showWishlistPrices`). **He turned them on (13 Dec 2026)**,
  so the estimated max price is published. Prices paid and totals never are, so the Book
  fair page shows each book's estimate but no sum per stand or hall. Weight sums are not money and
  are shown (per stop, hall and group, and what is left to buy). That page also
  publishes each wish's fair stand and stop; visitors' ticks stay in their own browser.
- Wishlist covers and store prices (decided 15 Dec 2026): each item gets a cover and a
  Neel wa Furat link (`enrich.py neelwafurat --wishlist`). The store's price is shown
  only for the same edition (same publisher), in its own currency, with the date it
  was checked, and roughly converted to pounds at `config.egpPer` (1 QAR ≈ 14.8 EGP).
  The site can group the wishlist by priority or by publisher. Amazon.eg was asked for
  and ruled out: its robots.txt disallows every page to Claude's user agents.
- The build's `audit()` enforces this list: it fails if a record has a field
  outside the allowed set, if Notes text appears in the output (outside a Wikipedia
  excerpt, which may quote a series name that is also a note), or if the book
  count includes Unconfirmed rows.
- No names, addresses or contact details of the owner anywhere on the site.
- Extra details (decided 13 Dec 2026): ISBN, page count, cover, rating with its vote
  count, a link to the book's Neel wa Furat page, the store's current price, and read
  status are published. Covers are links to covers.openlibrary.org or
  www.neelwafurat.com/images/; the audit rejects any other host. The one exception is
  aseeralkotb covers (below), which are copied into `site/covers/` at Nasser's request
  so that visitors never load aseeralkotb's servers. A price is published only while `showRetailPrices` is on, only for the same
  edition (same publisher), and always with its currency. It is never what Nasser paid.
- Publishers' descriptions are copyrighted. Do not copy them into the site or the repo;
  the store link is how a visitor reads one.
- Descriptions (decided 14 Dec 2026): a short excerpt from the book's Wikipedia article,
  shown folded under «نبذة» with a link to the article and to CC BY-SA 4.0, the
  licence it is quoted under. Only books with an article get one. The audit rejects a
  description that is not from ar/en.wikipedia.org or is longer than an excerpt.
- Covers for books with none (decided 14 Dec 2026): the page draws one (title on a
  category colour). If `googleBooksKey` is set in `site/config.json`, the visitor's
  browser then asks Google Books live for each such book as it scrolls into view
  (`site/js/covers.js`). Google's API terms forbid storing what the API returns, so
  Google covers are never written to the JSON, the caches or the repo. Each Google
  cover links to its Google Books page and is credited «الغلاف من Google Books», as
  Google's branding rules require. The key is a browser key: it is public by design and
  must be restricted to the site's address and the Books API.

## Extra details (`scripts/enrich.py`)

- `scripts/enrich.py openlibrary` looks up each distinct work (normalized title plus
  author surnames, see `lookup_key()`) on Open Library's search API, one request a
  second, and caches the result in `data/enrichment/openlibrary.json` (gitignored).
  A cached work is not looked up again unless `--refresh` is passed.
- A match needs the title to agree (equal, or one contained in the other covering
  at least 60% of it) and the author to agree (`author_matches()`): the surnames are
  equal once long vowels are dropped (راسل / رسل), or one author's first and last
  names both appear as written, in any order (`Dickens Charles`). A surname is never
  compared with the other side's first names: with long vowels dropped, محمود reads
  as محمد, and that once matched Mustafa Mahmoud to other authors' books. Translated
  works filed under a Latin or Cyrillic author name therefore do not match. That is
  deliberate: a wrong rating is worse than none.
- Volumes and sets (`title_matches()`, `find_series()`, `split_volumes()`):
  - A subtitle after a colon may be missing on one side, but then the parts before
    it must be equal, so «شيرلوك هولمز: الأعمال الكاملة» never matches «مغامرات شيرلوك هولمز».
  - When several rows share the part before the colon («مدن الملح: التيه»,
    «مدن الملح: الأخدود»), the part after it names the volume and must be in the
    store's title too. Otherwise each volume would match the five-volume set.
  - A store title naming a set (ثلاثية, مجموعة, الأعمال الكاملة, set, trilogy) does not
    match a title without one.
  - A work held as several volumes under one title (الجريمة والعقاب 1 and 2) gets the
    link, cover and rating but no ISBN, page count or price: one listing cannot
    describe each volume. Mustafa Mahmoud's series numbers do not count as volumes.
- Each run first rechecks the cached matches against the current rules and looks up
  again any that no longer pass, so a stricter rule cleans the caches by itself.
- Ratings are Open Library's readers' averages. Most Arabic books have none.
- `scripts/enrich.py neelwafurat` searches www.neelwafurat.com once per edition
  (`edition_key()`: work plus the publisher's distinctive words, see `same_publisher()`),
  1.5 seconds apart, and caches the result in `data/enrichment/neelwafurat.json`.
  When the first page of results has the work but not Nasser's publisher, it searches
  again with the publisher's name added. A same-publisher result is an **edition**
  match: its book page is read for the ISBN and page count, and its price is used.
  Otherwise it is a **work** match: only the link and the cover (when Open Library has
  none) are used. The store shows prices in the visitor's currency (QAR from Qatar).
  It has no robots.txt and its policy page says nothing about automated access
  (checked 13 Dec 2026).
- A book's page opens only with `&search=books` after its id: without it the store
  answers with a server error (found 19 Dec 2026, when Nasser said the links did not
  open). `nwf_link()` builds every link that way, the audit rejects one without it,
  and the Sheet's Wishlist column J uses the same form.
- Search results cut author names short («غازي بن عبد الرحم...»), often before the
  surname. When a result's title matches but its shortened author does not, the
  book's page is read for the full name (at most three pages per search).
- When the chosen listing has no picture, another matching edition's cover is kept as
  `otherCover` and used last.
- `--retry` looks up again only the cached books with no match or no cover.
- Availability (19 Dec 2026): a result card's `bavail` line is empty while the book is in
  stock, reads «يتوفر في 48 ساعة» when the store can get it within two days, and «نافد»
  when it is sold out (others seen: «تحت الطبع», «ملغى»). `nwf_cards()` keeps it as
  `availability`. Among same-edition listings the lookup prefers one in stock, and when
  the chosen listing is not in stock it keeps the cheapest in-stock edition of the same
  book as `inStockElsewhere`. A refresh reuses a cached listing's ISBN and page count
  rather than reading its page again.
- The wishlist page tags a wish «نافد» (or «تحت الطبع», «ملغى») when no edition of it is
  in stock (Nasser asked for this, 19 Dec 2026). `store_status()` in `build_data.py`
  reads the store's wording, and `enrich.nwf_in_stock()` uses it too. When the wished
  edition is sold out but another is in stock, the store link goes to that one, with no
  price and no tag. Bought and owned wishes get no tag. The wishes Claude found by
  hand (39, row 35 «المتشائل» on 21 Dec 2026, listed under its full title, and 18 more on
  24 Dec, 13 of which only the Sheet's column J had) are in
  `data/enrichment/neelwafurat-manual.json` (gitignored), which `enrich.py` never rewrites.
  `parts` in an entry lists the other volumes of a set sold apart (فاوست, شارع بريك لين,
  مدارات الشرق): the link opens the first and `price` is for all. An entry gives its own
  `rank` only where the lookup has none. A listing found by hand for the Sheet belongs here too.
  Since 21 Dec 2026 such an entry comes first (`store_entry()`), with the lookup's rank.
- Printed listings only (24 Dec 2026). The store sells e-books («كتاب إلكتروني/epub»),
  audiobooks («كتاب مسموع») and discs under a book's own title, and its book search mixes them
  in. `on_paper()` drops them from both lookups and from the weights, and a cached match to one
  no longer passes. Where the store has no printed copy, only the picture is kept (a match with
  no `id`: no link, price or ISBN). Until then 37 wishes and 32 books linked to one, most of
  them with its price, ISBN and page count. The popularity rank still counts every format, so
  the buying order did not move for that. Run the wishlist and the catalogue lookups one after
  the other: each drops the other's outdated matches before they are looked up again.
- A publisher added to the Sheet changes the book's edition key, so it needs a new
  store lookup. Until then (and if that lookup finds nothing) the build falls back to
  the entry under the same work with no publisher, and uses only its link and cover,
  never its ISBN or price. `aseeralkotb.py` counts that cover too, so it does not
  download one the site will not use.
- ISBNs are published only for the book's own edition (Nasser chose this, 15 Dec
  2026, over borrowing another edition's ISBN). Sources, in order: Neel wa Furat's
  page for the same edition, then `scripts/enrich.py oleditions`, which asks Open
  Library for an edition of the same work under the same publisher (`same_publisher`)
  whose own title matches and whose first author is ours (adaptations list the
  adapter first), then Nasser's copy of aseeralkotb's data (below). A book with no
  publisher in the Sheet cannot get a looked-up ISBN (475 rows had none on 15 Dec 2026),
  but Nasser can type one into the Catalogue's ISBN column (J), which wins over all of these.
- Title and author over edition (decided 18 Dec 2026). Another session's audit gave two
  reports (`isbn_verify_all` and `missing_info`, 18 Dec 2026). Nasser then chose to fill
  every suggested publisher and said the book's title and author matter more to him than
  the exact edition. So 409 rows with no publisher got the publisher of the matching
  listing. The order of preference: another row of the same work, then the store and the
  aseeralkotb dump when they agree, then the listing the ISBN came from, then the store
  alone, then the dump. A publisher the catalogue already uses for the same author wins,
  and names are written in the catalogue's own spelling. Each such row's Notes end
  `⚠ Check publisher`. Column J got that listing's ISBN (339 rows), plus 25 checked
  same-publisher ISBNs, but never for a multi-volume work or a listing of one part or a
  set. Rows whose publisher differs from the store's edition were left alone. Nine
  missing authors were filled where the store or Open Library named one that Claude could
  confirm.
- Blank authors (19 Dec 2026): Nasser asked for the rest to be filled. 18 of 44 were, each
  from a listing with the same title (and publisher, where the row has one) on Neel wa
  Furat, Open Library or the aseeralkotb dump, in the catalogue's own spelling where the
  author was already there. Anthologies the store credits to «مجموعة من المؤلفين» read
  «مجموعة مؤلفين», as one row already did. Three less certain ones carry `⚠ Check author`
  in Notes. The other 26 stay blank: ألف ليلة وليلة (8 rows, anonymous), books with no
  personal author (dictionaries, museum and travel guides, course readers, activity books,
  a store edition that names none) and six that no source lists.
- Every looked-up ISBN must pass `valid_isbn()`: the check digit adds up, and a 13-digit
  one starts 978 or 979 (the stores list shop barcodes such as 628… and 622… as ISBNs).
  An invalid one is skipped for the next source, and the audit rejects any invalid ISBN.
- Neel wa Furat archive (21 Dec 2026): Nasser put his own copy of the whole store in `neel/`
  (gitignored, 7.4 GB): `neel/data/nwf.sqlite`, 678,499 listings in its four stores (lb, eg, ae,
  sa) with title, full author, translator, publisher, series, ISBN, pages, format, availability,
  price and price history, the store's popularity rank, category and the blurbs, crawled 19–21 Dec
  2026 by its own crawler (`neel/README.md`; Nasser runs it, Claude does not: it requests far
  faster than the lookups here allow). `enrich.py neelwafurat --archive [--wishlist] [--refresh]`
  answers from it in seconds, with no request to the store: the same cache file and match
  rules, plus the work's best `rank`. A book the archive cannot match keeps the store lookup's
  match; an edition a store lookup found (another title or spelling) is kept, with the rank; the
  listing an earlier lookup chose stays chosen, so a book's link, pages and cover do not churn. A
  book with no author needs the very same title there. `«؛»` counts as a subtitle colon in
  `title_matches()` (the store writes «دلشاد ؛ سيرة الجوع والشبع»). The blurbs are publishers' and
  the store's text: read them only to judge a book, never copy them out. The archive's prize
  mentions (`award`) name a prize anywhere in a blurb, often the author's: leads, not evidence.
  First run, 21 Dec 2026: 1,976 of 2,480 cached books matched (was 1,872), 1,200 with an ISBN
  (1,057), 1,247 with a page count (1,128), and 1,627 with a rank; the catalogue gained 27 ISBNs
  and 40 page counts, the wishlist 284 ISBNs and 337 page counts.
- Weight estimate (21 Dec 2026, Nasser asked for a weight estimator for the wishlist). The store
  lists an edition's page size («حجم»), binding, volumes and page count but no weight.
  `enrich.py specs --wishlist` (archive only, every book each run, seconds) copies those for the
  listing the site links each wish to (`store_entry()`, so a hand-found one first); with no page
  count there, the in-stock edition beside it, then the middle page count of the work's other
  paper editions in the archive (`basis: otherEdition`). `estimate_grams()` in `build_data.py`
  turns them into grams: 29 g a volume plus 36 g per page per m² of page, plus about 3 kg per m²
  for a hard cover («غلاف كرتوني» or «فني»); a listing sized «24×17», the store's catch-all, counts
  as 0.0356 m². The formula was fitted on the ~900 records in the aseeralkotb dump whose weight is
  not its default 400 g (98% are), joined to the archive by ISBN: for a softcover of known size, hold-out error 3% in the median and
  80% within 13%. It is much looser for the other fifth of the wishes (checked 22 Dec 2026): «24×17»
  listings 20% in the median and 80% within 40%, hard covers 11% and 60% on only 22 records. The
  total of 531 books with the wishlist's mix came out within about 5% (229 kg: 226 to 238). The
  dump's weights are the shop's own figures; nothing has been put on a scale yet. Those weights only fitted the formula;
  none is published. A wish with no page count anywhere gets the middle wish's weight
  (`basis: typical`), and the pages say how many. 21 Dec 2026: 514 wishes weighed from their own
  edition, 83 from another, 58 typical (360 g); the 650 still to buy came to about 282 kg (229 kg
  on the fair route, 53 kg not at the fair). Run `specs` after the store lookups and before the build.
  The pages count bags of a size the visitor sets, and the fair page compares what is left with
  the bags the visitor has (`ui.js` `BAG_FIELDS`, kept in the browser). The defaults are Nasser's
  (21 Dec 2026): cardboard bags that take 32 kg, four of them. What extra bags cost is money
  spent: it stays off the site and out of the repo.
- `scripts/enrich.py wikipedia` finds each work on Wikidata (label search, then
  Wikipedia's full-text search), keeps an item only if it has an author (P50) who
  passes `author_matches()`, a title that passes `title_matches()`, is not a film,
  person, series of episodes or the like (`NOT_BOOKS`), and has an article in the
  book's language or English. Three traps found in the first full run (14 Dec 2026):
  a sitelink can redirect elsewhere (Brida → Paulo Coelho), so a summary whose title
  differs from the sitelink is refused; Wikidata links some books to a list of the
  author's works, so `قائمة …`/`List of …` pages are refused; a book series item
  carries its books' titles as aliases (عبقرية عمر → عبقريات العقاد الإسلامية), so a
  series (`SERIES_KINDS`) counts only under its own label or page title.
  It stores the article's first sentences, at most 400
  characters (`excerpt()`), in `data/enrichment/wikipedia.json`. Books with no author
  are skipped. Requests are read-only and one at a time; `maxlag` is not sent, because
  it refuses reads whenever Wikidata's query service lags. Wikimedia allows anonymous
  scripts 10 requests a minute and identified ones 200, so these requests (and only
  these) send a User-Agent naming the public repo as the contact, as Nasser agreed
  (14 Dec 2026).
- Goodreads datasets (14 Dec 2026): Nasser put two on this Mac, `goodreads/` (UCSD
  Book Graph, late 2017) and `goodreads2/` (a 2020 Kaggle copy). UCSD's page says
  "academic use only. Please do not redistribute them or use for commercial
  purposes"; the Kaggle licence could not be read; Goodreads' terms forbid publishing
  its listings. Nasser chose to use them **only on this Mac, to find ISBNs**:
  `scripts/goodreads_isbns.py` writes `data/enrichment/isbns.json`, and the Open
  Library lookup tries those ISBNs when its title search fails. Never publish
  anything from them (ratings, descriptions, covers, ISBNs) and never commit them
  (`.gitignore` lists both). They match only ~140 of 1370 works, nearly all English.
- Do not scrape Goodreads (its terms forbid it). aseeralkotb.com asks bots to use
  its `/.well-known/search` endpoint instead of crawling pages, and its pages sit
  behind a JavaScript bot check: do not work around that check. diwanegypt.com is
  behind a Cloudflare challenge, and kotobna.net's robots.txt disallows `/search`.
- aseeralkotb data (15 Dec 2026): Nasser put `aseeralkotb110000.json` in the repo folder,
  his own copy of about 70,000 records from aseeralkotb's book API (669 MB, gitignored,
  never committed). `scripts/aseeralkotb.py` reads it on this Mac and matches only the
  book's own edition (same normalized title, `same_publisher`); their author names are
  mostly Latin transliterations and cannot be compared. It keeps the ISBN (check digit
  valid; an English title needs a 978-0/978-1/979 ISBN; none for a set listed in
  brackets), page count and year, and for a book no other source gives a cover, downloads
  the cover once into `site/covers/asr-<id>.webp` (about 90 files, 1 MB). Nasser also
  asked for its descriptions and prices. Descriptions are publishers' copyrighted text
  and stay off the site and out of the repo. Prices are not published; `--prices`
  prints a private estimate. Neither Claude nor the scripts call aseeralkotb's API:
  only the cover files are fetched, from its CDN.

## Conventions

- UI is Arabic-first and RTL, with an English toggle. Use `dir="auto"` on any
  field that may hold Latin text.
- No backend, no database, no tracking scripts. Everything is static files plus one JSON per dataset.
- Offline and the barcode scan (20 Dec 2026, for the book fair; see docs/SITE_SPEC.md):
  `site/sw.js` keeps the site on the phone. Its file list and version are written at
  deploy time by `scripts/stamp_sw.py` (the workflow runs it on the copy it publishes);
  never commit a stamped `sw.js` (a test checks). `site/js/ean.js` reads book barcodes
  where the browser cannot; `tests/ean_decoder.mjs` (run in CI) draws barcodes, blurred,
  noisy and slanted, and fails on any wrong number. No library was added for either.
- Keep dependencies minimal: `openpyxl` for the build, nothing for the site.
  On every push to `main`, GitHub Actions runs the tests and deploys `site/`.
- The site is marked `noindex`, so search engines leave it out. Visitors need the link.
- Commit messages are in English.
