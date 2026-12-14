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

## Ratings, covers, prices and page counts

Two lookups add these. Run them before `build_data.py`; each remembers what it
has found in `data/enrichment/`, so later runs only look up new books:

```bash
.venv/bin/python scripts/enrich.py openlibrary
.venv/bin/python scripts/enrich.py neelwafurat
```

- **Open Library** gives readers' ratings, plus covers and page counts. It knows
  English books well and Arabic books poorly.
- **Neel wa Furat** finds your edition (same publisher) and gives its ISBN, page
  count, cover and current price, plus a link to the book's page there. If it only
  has another edition, the site shows the link and that edition's cover.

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
| `scripts/enrich.py` | Looks books up on Open Library and Neel wa Furat and caches what it finds in `data/enrichment/`. |
| `site/config.json` | Site title and switches: `showWishlistPrices`, `showShelves`, `excludeUnconfirmed`, `showReadStatus`, `showRetailPrices`, and `minRatings` (fewest votes for a rating to be shown). Rebuild after changing it. |
| `site/categories.json` | Arabic and English label for each category. Add a line when you add a category in the Sheet. |
| `.github/workflows/pages.yml` | On every push to `main`: run the tests, then publish `site/` to GitHub Pages. |
| `CLAUDE.md`, `docs/SITE_SPEC.md` | The data layout, house rules and the original spec. |

GitHub Pages must be set to **Settings → Pages → Source: GitHub Actions**.
