# Site spec: "مكتبتي" / My Library

## Goal

Build a shareable, mobile-first site. Family and friends can browse the
collection, check whether Nasser already owns a book (a gift guard), and see
what he wants next. Nasser can also use it on his phone at the Cairo book fair
to check titles before he buys.

## Pages

1. **Library (home)**
   - A search box. It uses the normalized match in `CLAUDE.md` and searches title and author.
   - Filters:
     - category (multi-select);
     - language (Arabic / English);
     - cabinet (1–5, 7–9).
   - Sort options: title (Arabic collation), author, and shelf order (default).
   - Result cards show the title, author, `vol. n` when present, the publisher,
     a category chip and a shelf badge (e.g. `خزانة 3 · رف 5`).
   - Show a count line, e.g. "1,518 كتاباً".
   - The full list is small (about 1.5k rows). Filter on the client with no
     pagination, but render lazily or virtualize if it scrolls slowly on a phone.
2. **Do I own it? / هل عندي هذا الكتاب؟**
   - A single big input with instant results.
   - With matches, show them with their shelves.
   - With no match, show a clear "Not in the library" message.
   - This page is the one to bookmark on the phone.
   - It also takes an ISBN (added 20 Dec 2026, for the book fair): typed, or read from the
     book's barcode with the phone's camera («امسح الباركود»). An ISBN finds only the same
     edition, and not every book has one on file, so a miss says so and offers a title
     search instead of "Not in the library". A 10-digit ISBN on file matches its 13-digit
     form. The camera uses the browser's own `BarcodeDetector` where there is one (Chrome
     on Android) and `site/js/ean.js`, a small EAN-13 reader, elsewhere (Safari on the
     iPhone). Frames stay in the page; nothing is sent or kept.
3. **Wishlist / قائمة الأمنيات**
   - Grouped by priority (High → Low).
   - Mark items that are bought and items flagged as already owned. Hide them by default, with a toggle to show them.
   - Prices stay hidden unless `config.showWishlistPrices` is true.
   - A short intro line for gift-givers.
   - Weight (added 21 Dec 2026): each book shows its estimated weight («نحو 380 غ», with
     what it rests on in a tooltip), group headings show their weight, and a line above the
     list sums what is left to buy and counts the bags it fills at a bag size the visitor
     sets (remembered in the browser; 32 kg until changed, the size of Nasser's cardboard bags).
4. **Book fair / المعرض** (added 19 Dec 2026)
   - A walking route through the Cairo book fair to collect the wishlist: one stop per
     publisher's stand, numbered in walking order, hall by hall (`#/fair/3` opens hall 3).
   - Each hall's map with its stands outlined and numbered; tap a number to see that
     stand's books. Each book shows its priority, the other edition to buy where the route
     uses one, its estimate when prices are on, and its weight. No price totals; weight
     totals per stop, per hall, for the books not at the fair, for what is left on the route
     (with the bags it fills) and for the ticked books. A second field, «حقائبك» (4 until
     changed, Nasser's own), says whether the bags hold what is left after the ticked books or
     how many more are needed. The price of an extra bag is money and stays off the site.
   - Tick boxes for what has been bought, kept in the visitor's browser only.
   - A priority filter (High / Medium / Low, remembered in the browser): hidden books' stops
     drop out and the path joins the stops that are left.
   - A search box that says which hall and stand has a book, and a list of the books whose
     publishers are not at the fair, with their priority and store link.
5. **Shelves / الخزائن**
   - A visual grid of the 8 cabinets × 7 shelves.
   - Each cell shows the number of books on that shelf. Tap a cell to list its books in order.
   - Each shelf links to the **shelf scan** (`#/isbn/3-5`, added 20 Dec 2026, not in the
     menu): its books in shelf order, scanned one after another with the camera left open
     («تخطَّ» for a book with no barcode), on to the next shelf at the end. A grid at
     `#/isbn` shows each shelf's progress. Scans stay in the browser until sent (copy,
     share or a file) for `scripts/isbn_scans.py` to check and Claude to write into the
     Sheet's ISBN column. A scan of an ISBN another book has on file goes to that book.
6. **Stats / إحصاءات**
   - Totals.
   - Books per category (bar chart; plain SVG/CSS is fine).
   - The top 15 authors by number of books.
   - Arabic vs English split.

## Tech

- **Build:** `scripts/build_data.py` (Python 3, `openpyxl`). It reads
  `data/library.xlsx` and writes `site/data/books.json` and
  `site/data/wishlist.json`. Each record carries a precomputed `key` (the
  normalized search key) and an `id`.
  - Validation: fail the build if a shelf code does not match `^[1-9]-[1-7]$`
    (except the two special values), or if a header is renamed.
  - Unit-test the normalization function against these pairs:
    - `الساعة الخامسة والعشرون` ↔ `ساعه خامسه وعشرون`
    - `أحلام مستغانمي` ↔ `احلام مستغانمي`
- **Site:** plain HTML, CSS and vanilla JS (ES modules) in `site/`. Use no
  framework unless it clearly pays for itself.
- **Fonts:** an Arabic web font (e.g. IBM Plex Sans Arabic or Noto Naskh Arabic)
  with a Latin fallback.
- **Deploy:** a GitHub Actions workflow runs on push to `main`: install
  openpyxl, run the build, then publish `site/` with the official Pages actions
  (`actions/upload-pages-artifact` and `actions/deploy-pages`).
- **Config:** `site/config.json` holds `siteTitle`, `showWishlistPrices` (false),
  `showShelves` (true) and `excludeUnconfirmed` (true).
- **Accessibility:**
  - real `<label>`s;
  - visible focus;
  - a colour contrast of at least 4.5:1;
  - `lang="ar"` / `dir="rtl"` on `<html>`, switched by the language toggle.
- **Performance:** with no build-time JS bundling, the first load should be
  under 300 KB excluding fonts.
- **Offline** (added 20 Dec 2026, Nasser asked for it before the book fair, where the
  signal is weak): `site/sw.js`, a service worker, keeps a copy of every site file (about
  3 MB: the pages, the data and the fair maps) on the visitor's phone after one visit,
  and serves the site from it, online or not. Covers in `site/covers/` and the web font
  are kept as they are seen; covers linked from other sites are not, and a cover that
  does not load is drawn instead. `scripts/stamp_sw.py` writes the file list and a
  version (a hash of the files) into the deployed `sw.js`; the committed one stays
  unstamped, so a local preview keeps nothing. A new deploy downloads in the background
  and the page offers «حدِّث الصفحة». The footer says «يعمل دون اتصال» once the copy is
  saved. `site/manifest.webmanifest` and `site/icons/` let a phone add the site to its
  home screen; on an iPhone that also keeps the copy and the fair ticks from being
  cleared after weeks without a visit.

## Update workflow (document it in README)

1. Edit the catalogue in the Claude Sheet.
2. Download it as `.xlsx` and replace `data/library.xlsx`.
3. Commit and push. The site rebuilds in about 1–2 minutes.

## Decisions to confirm with Nasser before building

- Site name, and whether the UI defaults to Arabic (assumed yes).
- Show shelf locations publicly? (Assumed yes: it helps family find a book to borrow.)
- Show wishlist prices? (Assumed no.)
- Add a "Spare copies / نسخ إضافية" page that lists duplicates he could give away? (Optional.)
- Use a custom domain, or `username.github.io/library`?

## Done when

- All five pages work on a 375 px-wide phone and on desktop, in both RTL and LTR.
- The search finds the books in the test pairs above, plus `دوستويفسكي` →
  the Dostoevsky titles.
- The `Unconfirmed` rows and all Notes are absent from the published JSON
  (check `site/data/*.json`).
- The README explains the update workflow in five lines or fewer.

## Decisions (confirmed by Nasser, 13 Dec 2026)

- Name: **مكتبتي · My Library**. The UI is Arabic by default, with an English toggle.
- Shelf locations: shown.
- Wishlist prices: shown (`showWishlistPrices: true`).
- "Spare copies" page: not built. The "2 copies" badge was removed too (14 Dec 2026): the site does not say how many copies there are.
- Covers for every book (14 Dec 2026): a drawn cover where no picture is known, replaced
  live by a Google Books cover when the visitor's browser finds one (credited, linked,
  never stored).
- Descriptions (14 Dec 2026): Wikipedia excerpts with credit and licence, where an
  article exists. No publisher blurbs.
- Address: `https://athba0.github.io/library/`, with no custom domain for now.
- Data: the xlsx stays on Nasser's Mac (gitignored). The build runs locally, and only
  `site/data/*.json` is committed. Actions only tests and deploys. This replaces the
  "Deploy" bullet under Tech above.

## Additions (agreed with Nasser, 13 Dec 2026)

- **Read next** page (`#/next`): unread books, one per work, ranked by Open Library
  rating with a Bayesian average (10 imaginary votes at the library's mean rating),
  plus a "pick one at random" button. Filters: language and category.
- The Catalogue sheet has a **Read** checkbox column (I). Read status is published
  (`showReadStatus: true`) and shown as a "Read" tag.
- Book cards show the cover, page count and rating when Open Library has them.
  Covers are linked from covers.openlibrary.org by cover ID, never copied into the repo.
- The library list can be sorted by rating.
- Book cards also show the ISBN, the current price at Neel wa Furat for the same
  edition (`showRetailPrices: true`), and a link to the book's page there, which has
  the publisher's description. Descriptions are not copied onto the site.
- aseeralkotb.com could not be used: its agent search endpoint answered every request
  with "429 Too many requests", and its book pages sit behind a bot check.
- Goodreads was ruled out: its terms forbid scraping and its API is closed.
