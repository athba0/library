// Small rendering helpers shared by the views.

import { data } from './data.js';
import { lang, money, t } from './i18n.js';

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (value) => String(value ?? '').replace(/[&<>"']/g, (c) => ENTITIES[c]);

export function categoryLabel(category = '') {
  const labels = data.categories[category];
  return labels ? labels[lang] : category;
}

export function bilingualCategory(category = '') {
  const labels = data.categories[category];
  return labels ? `${labels.ar} · ${labels.en}` : category;
}

export function shelfLabel(code) {
  if (!code) return '';
  if (code === 'desk') return t('desk');
  const [cabinet, shelf] = code.split('-');
  return t('shelf', cabinet, shelf);
}

const showShelves = () => data.config.showShelves !== false;

// A book in a result list. `compact` drops the publisher and category.
export function bookItem(book, { compact = false, withShelf = true } = {}) {
  const meta = [];
  if (!compact && book.publisher) meta.push(`<span dir="auto">${esc(book.publisher)}</span>`);
  if (book.vol) meta.push(`<span>${esc(t('vol', book.vol))}</span>`);
  if (!compact && book.pages) meta.push(`<span>${esc(t('pages', book.pages))}</span>`);
  if (!compact && book.isbn) meta.push(`<span class="nowrap">${esc(t('isbn'))} <bdi>${esc(book.isbn)}</bdi></span>`);
  if (book.rating) {
    meta.push(`<span class="rating" title="${esc(t('ratingSource'))}">${esc(t('rating', book.rating))}
      <span class="muted">(${esc(t('ratings', book.ratings))})</span></span>`);
  }

  const tags = [];
  if (!compact) tags.push(`<span class="chip">${esc(categoryLabel(book.category))}</span>`);
  if (withShelf && showShelves() && book.shelf) {
    tags.push(`<a class="shelf-badge" href="#/shelves/${esc(book.shelf)}">${esc(shelfLabel(book.shelf))}</a>`);
  }
  if (book.read) tags.push(`<span class="read-tag">✓ ${esc(t('read'))}</span>`);
  if (!compact && book.store) {
    const price = book.price ? ` · ${money(book.price, book.currency)}` : '';
    tags.push(`<a class="store-link" href="${esc(book.store)}" target="_blank" rel="noopener noreferrer"
      title="${esc(t('storeTitle'))}">${esc(t('store'))}${esc(price)} <span aria-hidden="true">↗</span></a>`);
  }

  // Covers are linked from Open Library or Neel wa Furat, never copied; no referrer is sent.
  // A book without one gets a cover drawn here, which covers.js may swap for Google's.
  // A linked cover that does not load (offline, say) is drawn too (see drawnOnError).
  let cover = '';
  if (!compact) {
    cover = book.cover
      ? `<img class="cover" src="${esc(book.cover)}" alt="" loading="lazy" decoding="async"
           referrerpolicy="no-referrer" width="56" height="84" data-tone="${tone(book.category)}"
           data-title="${esc(String(book.title).split(' / ')[0])}">`
      : `<div class="cover drawn-cover tone-${tone(book.category)}" data-id="${esc(book.id)}" aria-hidden="true">
           <span dir="auto">${esc(String(book.title).split(' / ')[0])}</span></div>`;
  }

  // A few lines from the book's Wikipedia article, quoted under its licence.
  const about = compact ? '' : aboutBlock(book.about);

  return `<li class="book${compact ? ' compact' : ''}">
    ${cover}
    <p class="book-title" dir="auto">${esc(book.title)}</p>
    ${book.author ? `<p class="book-by" dir="auto">${esc(book.author)}</p>` : ''}
    ${meta.length ? `<p class="book-meta">${meta.join('<span aria-hidden="true"> · </span>')}</p>` : ''}
    ${tags.length ? `<p class="book-tags">${tags.join('')}</p>` : ''}
    ${about}
  </li>`;
}

// A few lines from a book's Wikipedia article, folded under «نبذة», quoted under its licence.
export function aboutBlock(about) {
  if (!about) return '';
  return `<details class="about"><summary>${esc(t('about'))}</summary>
    <p lang="${esc(about.lang)}" dir="auto">${esc(about.text)}</p>
    <p class="about-credit">${t('aboutCredit', `<a href="${esc(about.url)}" target="_blank" rel="noopener noreferrer"
      lang="${esc(about.lang)}" dir="auto">${esc(about.title)}</a>`)}
      · <a href="${esc(t('licenseUrl'))}" target="_blank" rel="noopener noreferrer" lang="en">CC BY-SA 4.0</a></p>
  </details>`;
}

// One of six cover colours, the same for every book in a category.
function tone(category = '') {
  let hash = 0;
  for (const ch of String(category)) hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
  return hash % 6;
}

// Renders a long list a chunk at a time as the reader scrolls.
export function lazyList(listEl, sentinelEl, render, chunk = 60) {
  let items = [];
  let shown = 0;

  const more = () => {
    const next = items.slice(shown, shown + chunk);
    listEl.insertAdjacentHTML('beforeend', next.map(render).join(''));
    shown += next.length;
    requestAnimationFrame(() => {
      if (shown < items.length && sentinelEl.getBoundingClientRect().top < innerHeight + 800) more();
    });
  };

  const observer = new IntersectionObserver(
    (entries) => {
      if (entries[0].isIntersecting && shown < items.length) more();
    },
    { rootMargin: '800px 0px' },
  );
  observer.observe(sentinelEl);

  return {
    set(nextItems) {
      items = nextItems;
      shown = 0;
      listEl.innerHTML = '';
      more();
    },
    disconnect: () => observer.disconnect(),
  };
}

// A linked cover that does not load (offline at the fair, or gone from the other
// site) turns into a drawn one: its title on its colour, from the img's data-title
// and data-tone. Images do not bubble their errors, so this listens on the way down.
export function drawnOnError(root = document) {
  root.addEventListener(
    'error',
    (event) => {
      const img = event.target;
      if (!(img instanceof HTMLImageElement) || !img.classList.contains('cover') || !('tone' in img.dataset)) return;
      const drawn = document.createElement('div');
      drawn.className = `cover drawn-cover tone-${img.dataset.tone}`;
      drawn.setAttribute('aria-hidden', 'true');
      const title = document.createElement('span');
      title.dir = 'auto';
      title.textContent = img.dataset.title || '';
      drawn.append(title);
      img.replaceWith(drawn);
    },
    true,
  );
}

// Weights: each wish carries an estimate in grams (build_data.estimate_grams, from its edition's
// page count, page size and binding). The bag size the totals are counted in, and on the fair page
// how many bags the visitor has, are the visitor's own, kept in this browser. The defaults are
// Nasser's: cardboard bags that take 32 kg each, four of them (21 Dec 2026).
const BAG_FIELDS = {
  size: { key: 'library.bagKg', min: 1, max: 100, fallback: 32, label: 'weight.bagLabel', unit: 'weight.kgUnit' },
  have: { key: 'library.bagsHave', min: 0, max: 50, fallback: 4, label: 'weight.haveLabel', unit: '' },
};

function stored(field) {
  const { key, min, max, fallback } = BAG_FIELDS[field];
  try {
    const raw = localStorage.getItem(key);
    const value = Number(raw);
    if (raw !== null && raw !== '' && Number.isInteger(value) && value >= min && value <= max) return value;
  } catch {
    // no storage
  }
  return fallback;
}

export const bagKg = () => stored('size');
export const bagsHave = () => stored('have');
export const gramsOf = (items) => items.reduce((sum, item) => sum + (item.weight?.grams || 0), 0);
export const bagsFor = (grams) => Math.ceil(grams / (bagKg() * 1000));

export function weightTag(item) {
  if (!item.weight) return '';
  return `<span class="weight nowrap" title="${esc(t(`weight.basis.${item.weight.basis}`))}">${esc(t('weight.one', item.weight.grams))}</span>`;
}

// A number field for the bag size ('size') or the bags the visitor has ('have'). The fields are
// never redrawn, so typing in one is not interrupted; watchBagFields redraws the totals.
export function bagField(field, id) {
  const f = BAG_FIELDS[field];
  return `<label class="bag-size" for="${esc(id)}">${esc(t(f.label))}
    <input type="number" id="${esc(id)}" data-bag="${field}" min="${f.min}" max="${f.max}" step="1" inputmode="numeric"
      value="${stored(field)}">${f.unit ? ` ${esc(t(f.unit))}` : ''}</label>`;
}

export function watchBagFields(root, onChange) {
  root.addEventListener('input', (e) => {
    const f = BAG_FIELDS[e.target.dataset?.bag];
    if (!f) return;
    const value = Number(e.target.value);
    if (e.target.value === '' || !Number.isInteger(value) || value < f.min || value > f.max) return;
    try {
      localStorage.setItem(f.key, String(value));
    } catch {
      // ignore: storage may be full or turned off
    }
    onChange();
  });
}
