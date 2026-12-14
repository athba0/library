# مكتبتي · My Library

A small static website for browsing the home library: search that forgives
Arabic spelling variants, filters, a "Do I own it?" check for gift-givers and
book fairs, a "Read next" list of unread books ranked by readers' ratings, the
wishlist, a map of the cabinets and shelves, and a few stats.
It is hosted free on GitHub Pages.

## Updating the list

1. Edit the books in the Claude Sheet "Home library catalogue".
2. Download it as `.xlsx` and save it as `data/library.xlsx`.
3. Run `.venv/bin/python scripts/build_data.py`.
4. Commit `site/data/` and push. The site updates in a minute or two.

The `.xlsx` itself is never committed (`.gitignore` blocks it). It holds Notes
and prices, and this repository is public. Only the cleaned JSON goes online.

Tick the **Read** box in the Sheet for each book you have read, so "Read next"
leaves it out.

## Ratings, covers, prices, page counts and descriptions

Three lookups add these. Run them before `build_data.py`; each remembers what it
has found in `data/enrichment/`, so later runs only look up new books:

```bash
.venv/bin/python scripts/enrich.py openlibrary
.venv/bin/python scripts/enrich.py neelwafurat
.venv/bin/python scripts/enrich.py wikipedia
```

- **Open Library** gives readers' ratings, plus covers and page counts. It knows
  English books well and Arabic books poorly. When its title search finds nothing,
  it is asked by ISBN, if `data/enrichment/isbns.json` has some for the book (see
  below).
- **Neel wa Furat** finds your edition (same publisher) and gives its ISBN, page
  count, cover and current price, plus a link to the book's page there. If it only
  has another edition, the site shows the link and that edition's cover.
  `--retry` looks up again only the books that still have no match or no cover.
- **Wikipedia** gives the first lines of the book's article, shown under «نبذة» with
  a credit and its licence (CC BY-SA 4.0). Only books with an article get one.

`scripts/goodreads_isbns.py` finds ISBNs for the catalogue's books in the two
Goodreads datasets in `goodreads/` and `goodreads2/` and writes them to
`data/enrichment/isbns.json`. Run it before the Open Library lookup after adding
books. The datasets and the ISBNs stay on this Mac: the datasets' terms do not allow
publishing them, so they only help find books on Open Library.

```bash
.venv/bin/python -I scripts/goodreads_isbns.py
```

A book with no cover gets one drawn by the page. If `site/config.json` has a
`googleBooksKey`, each visitor's browser also asks Google Books for those books as
they scroll into view, and shows Google's cover with a credit and a link. Google's
terms do not allow storing these, so they are fetched fresh on every visit.

To get a key: in the Google Cloud console, create a project, enable the **Books
API**, and create an **API key**. Restrict it to **Websites**
`https://athba0.github.io/library/*` (add `http://localhost:8000/*` to try it
locally) and to the **Books API**. The key appears in the public page, which is
normal for this kind of key; the restrictions stop others using it.

The first full run of each takes a few hours, because they ask one question at a
time. The `data/enrichment/` files are not committed: they list every title in
the Sheet, Unconfirmed ones included.

## First-time setup on a new computer

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Preview the site locally at http://localhost:8000:

```bash
python3 -m http.server 8000 --directory site
```

Run the tests:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## How it fits together

| Path | What it is |
|---|---|
| `scripts/build_data.py` | Reads the xlsx, checks headers and shelf codes, and writes `site/data/books.json` and `wishlist.json`. It refuses to write if the output would include Notes, prices paid or Unconfirmed rows. |
| `site/` | The website: plain HTML, CSS and JavaScript modules, no build step. |
| `scripts/enrich.py` | Looks books up on Open Library, Neel wa Furat and Wikipedia and caches what it finds in `data/enrichment/`. |
| `site/config.json` | Site title and switches: `showWishlistPrices`, `showShelves`, `excludeUnconfirmed`, `showReadStatus`, `showRetailPrices`, `minRatings` (fewest votes for a rating to be shown), and `googleBooksKey` (see above). Rebuild after changing it. |
| `site/categories.json` | Arabic and English label for each category. Add a line when you add a category in the Sheet. |
| `.github/workflows/pages.yml` | On every push to `main`: run the tests, then publish `site/` to GitHub Pages. |
| `CLAUDE.md`, `docs/SITE_SPEC.md` | The data layout, house rules and the original spec. |

GitHub Pages must be set to **Settings → Pages → Source: GitHub Actions**.
