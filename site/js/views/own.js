// "Do I own it?": one big search box with an instant yes or no. Made to be
// bookmarked on a phone and used at a book fair or before buying a gift.
// The box also takes an ISBN, typed or read from the book's barcode by the camera.

import { data } from '../data.js';
import { t } from '../i18n.js';
import { readIsbnQuery, toIsbn13 } from '../isbn.js';
import { matches, normalize, queryTokens } from '../normalize.js';
import { canScan, openScanner } from '../scan.js';
import { bookItem, esc } from '../ui.js';

const LIMIT = 30;
let query = '';
let wishKeys = null;
let byIsbn = null;

export const title = () => t('own.title');

function onWishlist(tokens) {
  wishKeys ??= data.wishlist.map((w) => ({ w, key: normalize(`${w.title} ${w.author || ''}`) }));
  return wishKeys.some(({ w, key }) => !w.owned && !w.bought && matches(key, tokens));
}

// Books by ISBN-13, so a scanned 978… finds a book stored with its old 10-digit ISBN.
function booksWithIsbn(isbn) {
  if (!byIsbn) {
    byIsbn = new Map();
    for (const b of data.books) {
      const key = toIsbn13(b.isbn);
      if (key) byIsbn.set(key, [...(byIsbn.get(key) || []), b]);
    }
  }
  return byIsbn.get(isbn) || [];
}

const CAMERA_ICON = `<svg aria-hidden="true" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor"
  stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 8.5A2.5 2.5 0 0 1 5.5 6H8l1.5-2h5L16 6h2.5A2.5 2.5 0 0 1 21 8.5v9a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"/><circle cx="12" cy="13" r="3.5"/></svg>`;

export function render(view) {
  const scan = canScan();
  view.innerHTML = `
    <h1>${esc(t('own.title'))}</h1>
    <div class="search big">
      <label for="own-q">${esc(t('own.label'))}</label>
      <div class="own-row">
        <input id="own-q" type="search" autocomplete="off" spellcheck="false" enterkeyhint="search"
               dir="auto" aria-describedby="own-hint" value="${esc(query)}">
        ${scan ? `<button type="button" class="scan-button">${CAMERA_ICON}<span>${esc(t('scan.button'))}</span></button>` : ''}
      </div>
      <p id="own-hint" class="hint">${esc(t(scan ? 'own.hintScan' : 'searchHint'))}</p>
    </div>
    <div class="verdict" role="status"></div>
    <ol class="results"></ol>`;

  const input = view.querySelector('#own-q');
  const verdict = view.querySelector('.verdict');
  const list = view.querySelector('.results');
  let closeScanner = null;

  const showBooks = (found) => {
    verdict.className = 'verdict yes';
    verdict.innerHTML = `<p class="verdict-head"><span aria-hidden="true">✓</span> ${esc(t('own.yes'))}</p>
      <p>${esc(t('books', found.length))}</p>`;
    list.innerHTML =
      found.slice(0, LIMIT).map((b) => bookItem(b, { compact: true })).join('') +
      (found.length > LIMIT ? `<li class="more">${esc(t('own.more', found.length - LIMIT))}</li>` : '');
  };

  // An ISBN finds only the same edition, and not every book has one on file,
  // so a miss is not a no: it says so and offers a title search.
  const showIsbn = (isbnQuery) => {
    list.innerHTML = '';
    if (isbnQuery.partial) {
      verdict.className = 'verdict';
      verdict.innerHTML = `<p class="hint">${esc(t('own.isbnMore'))}</p>`;
      return;
    }
    if (isbnQuery.bad) {
      verdict.className = 'verdict maybe';
      verdict.innerHTML = `<p>${esc(t('own.isbnBad'))}</p>`;
      return;
    }
    const found = booksWithIsbn(isbnQuery.isbn);
    if (found.length) {
      showBooks(found);
      return;
    }
    const onFile = data.books.filter((b) => b.isbn).length;
    verdict.className = 'verdict maybe';
    verdict.innerHTML = `<p class="verdict-head">${esc(t('own.isbnNo'))}</p>
      <p>${esc(t('own.isbnNoDetail', onFile, data.books.length))}</p>
      <p><button type="button" class="link-button search-title">${esc(t('own.searchTitle'))}</button></p>`;
    verdict.querySelector('.search-title').addEventListener('click', () => {
      input.value = '';
      query = '';
      update();
      input.focus();
    });
  };

  const update = () => {
    const isbnQuery = readIsbnQuery(query);
    if (isbnQuery) {
      showIsbn(isbnQuery);
      return;
    }
    const tokens = queryTokens(query);
    if (!tokens.length) {
      verdict.className = 'verdict';
      verdict.innerHTML = '';
      list.innerHTML = '';
      return;
    }
    const found = data.books.filter((b) => matches(b.key, tokens));
    if (found.length) {
      showBooks(found);
    } else {
      verdict.className = 'verdict no';
      verdict.innerHTML = `<p class="verdict-head"><span aria-hidden="true">✗</span> ${esc(t('own.no'))}</p>
        <p>${esc(t('own.noDetail'))}</p>
        ${onWishlist(tokens) ? `<p class="wish-hint"><a href="#/wishlist">${esc(t('own.onWishlist'))}</a></p>` : ''}`;
      list.innerHTML = '';
    }
  };

  input.addEventListener('input', () => {
    query = input.value;
    update();
  });
  view.querySelector('.scan-button')?.addEventListener('click', (event) => {
    closeScanner = openScanner(
      (isbn) => {
        input.value = isbn;
        query = isbn;
        update();
      },
      { opener: event.currentTarget, onClose: () => (closeScanner = null) },
    ).close;
  });
  update();
  input.focus();
  return () => closeScanner?.();
}
