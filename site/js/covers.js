// Covers for books that have none in books.json.
//
// Each such card starts with a cover drawn by the page (see bookItem in ui.js). If
// config.json holds a Google Books API key, the visitor's browser then asks Google
// Books for the book once its card scrolls into view. Google's API terms forbid
// keeping what the API returns, so nothing is stored: results live in memory for
// this visit only. A Google cover links to the book's Google Books page and says
// where it came from, as Google's branding rules require.
//
// A Google result is used only if it passes the same kind of checks as the build's
// matches (scripts/enrich.py): the titles agree and the authors share a surname.
// A wrong cover is worse than the drawn one.

import { data } from './data.js';
import { t } from './i18n.js';
import { normalize } from './normalize.js';
import { esc } from './ui.js';

const API = 'https://www.googleapis.com/books/v1/volumes';
const FIELDS = 'items(volumeInfo(title,subtitle,authors,imageLinks/thumbnail,canonicalVolumeLink,infoLink))';
const PARALLEL = 2;

const results = new Map(); // book key -> Promise of {img, link} or null, for this visit only
const queue = [];
let running = 0;
let stopped = false; // Google refused (quota or key): stop asking for this visit
let byId = null;

// --- Matching (mirrors scripts/enrich.py) ------------------------------------

const LONG_VOWELS = /[اويىءؤئ]/g;
const SET_WORDS = ['ثلاثيه', 'رباعيه', 'خماسيه', 'مجموعه', 'اعمال كامله', 'set', 'collection', 'trilogy', 'boxed'];
const BRACKETS = /\s*[([][^)\]]*[)\]]/g;

const skeleton = (word) => word.replace(LONG_VOWELS, '') || word;

export function cleanTitle(title, whole = false) {
  let text = String(title ?? '').replace(BRACKETS, '').split(' / ')[0];
  if (!whole) text = text.split(':')[0];
  return normalize(text).replace(/[-–—_.,،؛;:!?؟"'«»]/g, ' ').split(/\s+/).filter(Boolean).join(' ');
}

function titlesAgree(a, b) {
  if (!a || !b) return false;
  if (a === b) return true;
  const [short, long] = a.length <= b.length ? [a, b] : [b, a];
  return ` ${long} `.includes(` ${short} `) && short.length / long.length >= 0.6;
}

const namesASet = (title) => {
  const text = ` ${cleanTitle(title, true)} `;
  return SET_WORDS.some((w) => text.includes(` ${w} `));
};

export function titleMatches(ours, theirs) {
  if (namesASet(theirs) && !namesASet(ours)) return false;
  if (titlesAgree(cleanTitle(ours, true), cleanTitle(theirs, true))) return true;
  if (ours.includes(':') === theirs.includes(':')) return false;
  return cleanTitle(ours) === cleanTitle(theirs);
}

// Each person's normalized name words. Titles such as د. and bracketed parts are dropped.
function nameParts(names) {
  const people = [];
  for (const name of names) {
    for (const part of String(name ?? '').replace(/\([^)]*\)/g, ' ').split(/[،,]/)) {
      const words = normalize(part).split(/\s+/).filter((w) => w && !w.includes('.'));
      if (words.length) people.push(words);
    }
  }
  return people;
}

export function authorMatches(ourAuthor, theirNames) {
  const ours = nameParts([ourAuthor]);
  if (!ours.length) return false; // no author to check: too easy to pick the wrong book
  const theirs = nameParts(theirNames);
  const theirSurnames = new Set(theirs.map((p) => skeleton(p[p.length - 1])));
  if (ours.some((p) => theirSurnames.has(skeleton(p[p.length - 1])))) return true;
  const theirWords = new Set(theirs.flat());
  return ours.some((p) => theirWords.has(p[0]) && theirWords.has(p[p.length - 1]));
}

// --- Lookup ------------------------------------------------------------------

function query(book) {
  const title = String(book.title).replace(BRACKETS, '').split(' / ')[0].trim();
  const first = String(book.author ?? '').split(/[،,]/)[0];
  const surname = first.split(/\s+/).filter((w) => w && !w.includes('.')).pop() || '';
  return `intitle:${title}${surname ? ` inauthor:${surname}` : ''}`;
}

async function lookup(book) {
  const url = `${API}?${new URLSearchParams({
    q: query(book), maxResults: '5', printType: 'books', fields: FIELDS, key: data.config.googleBooksKey,
  })}`;
  const response = await fetch(url, { referrerPolicy: 'strict-origin-when-cross-origin' });
  if (response.status === 403 || response.status === 429) {
    stopped = true;
    return null;
  }
  if (!response.ok) return null;
  const { items = [] } = await response.json();
  for (const { volumeInfo: v = {} } of items) {
    const thumb = v.imageLinks?.thumbnail;
    if (!thumb || !v.title) continue;
    const titles = [v.title, v.subtitle ? `${v.title}: ${v.subtitle}` : ''].filter(Boolean);
    if (titles.some((title) => titleMatches(book.title, title)) && authorMatches(book.author, v.authors || [])) {
      return {
        img: thumb.replace(/^http:/, 'https:').replace(/&edge=curl/, ''),
        link: (v.canonicalVolumeLink || v.infoLink || '').replace(/^http:/, 'https:'),
      };
    }
  }
  return null;
}

function show(el, found) {
  if (!found || !found.link.startsWith('https://') || !el.isConnected) return;
  const card = el.closest('.book');
  const drawn = el.outerHTML;
  const credit = document.createElement('a');
  credit.className = 'google-credit';
  credit.href = found.link;
  credit.target = '_blank';
  credit.rel = 'noopener noreferrer';
  credit.title = t('googleCoverTitle');
  credit.innerHTML = `${esc(t('googleCover'))} <span aria-hidden="true">↗</span>`;
  const cover = document.createElement('a');
  cover.className = 'cover cover-link';
  cover.href = found.link;
  cover.target = '_blank';
  cover.rel = 'noopener noreferrer';
  cover.title = t('googleCoverTitle');
  cover.innerHTML = `<img src="${esc(found.img)}" alt="" width="56" height="84" decoding="async" referrerpolicy="no-referrer">`;
  cover.querySelector('img').addEventListener('error', () => {
    cover.insertAdjacentHTML('afterend', drawn); // the drawn cover comes back
    cover.remove();
    credit.remove();
  });
  el.replaceWith(cover);

  let tags = card.querySelector('.book-tags');
  if (!tags) {
    tags = document.createElement('p');
    tags.className = 'book-tags';
    card.append(tags);
  }
  tags.append(credit);
}

function pump() {
  while (running < PARALLEL && queue.length && !stopped) {
    const el = queue.shift();
    const book = byId.get(el.dataset.id);
    if (!book || !el.isConnected) continue;
    // Copies of a book share one lookup (book.key is its normalized title and author).
    if (results.has(book.key)) {
      results.get(book.key).then((found) => show(el, found));
      continue;
    }
    running += 1;
    const asked = lookup(book).catch(() => null);
    results.set(book.key, asked);
    asked
      .then((found) => {
        if (stopped && !found) results.delete(book.key);
        show(el, found);
      })
      .finally(() => {
        running -= 1;
        pump();
      });
  }
}

const visible = new IntersectionObserver(
  (entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      visible.unobserve(entry.target);
      queue.push(entry.target);
    }
    pump();
  },
  { rootMargin: '200px 0px' },
);

// Watches `root` for drawn covers and asks Google Books for each as it comes into view.
export function startCovers(root) {
  if (!data.config.googleBooksKey) return;
  byId = new Map([...data.books, ...data.wishlist].map((b) => [b.id, b]));
  const watch = () => {
    for (const el of root.querySelectorAll('.drawn-cover:not([data-watched])')) {
      el.dataset.watched = '1';
      visible.observe(el);
    }
  };
  new MutationObserver(watch).observe(root, { childList: true, subtree: true });
  watch();
}
