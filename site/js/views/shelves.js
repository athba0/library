// Shelves: the 8 cabinets x 7 shelves as a grid. Each cell shows how many
// books are on that shelf; choosing one lists them in order. #/shelves/3-5
// opens with shelf 3-5 chosen, so printed cabinet labels can link to it.

import { CABINETS, data } from '../data.js';
import { t } from '../i18n.js';
import { bookItem, esc, shelfLabel } from '../ui.js';

const SHELVES = ['1', '2', '3', '4', '5', '6', '7'];
let selected = '';
let detail = null;

export const title = () => t('shelves.title');

function byShelf() {
  const map = new Map();
  for (const b of data.books) {
    if (!b.shelf) continue;
    if (!map.has(b.shelf)) map.set(b.shelf, []);
    map.get(b.shelf).push(b);
  }
  return map;
}

function drawDetail(shelfMap, scroll) {
  if (!detail) return;
  document.querySelectorAll('.shelf-cell').forEach((cell) => {
    cell.setAttribute('aria-pressed', String(cell.dataset.code === selected));
  });
  if (!selected) {
    detail.innerHTML = `<p class="hint">${esc(t('shelves.pick'))}</p>`;
    return;
  }
  const books = shelfMap.get(selected) || [];
  detail.innerHTML = `
    <h2>${esc(shelfLabel(selected))} <span class="muted">(${esc(t('books', books.length))})</span></h2>
    ${books.length
      ? `<ol class="results numbered">${books.map((b) => bookItem(b, { withShelf: false })).join('')}</ol>
         <p><a href="#/isbn/${esc(selected)}">${esc(t('shelves.scanIsbn'))}</a></p>`
      : `<p class="hint">${esc(t('shelves.empty'))}</p>`}`;
  if (scroll) detail.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
}

export function render(view, param) {
  const shelfMap = byShelf();
  const max = Math.max(1, ...[...shelfMap.entries()].filter(([code]) => code !== 'desk').map(([, list]) => list.length));
  const level = (n) => (n ? Math.ceil((n / max) * 4) : 0);
  selected = shelfMap.has(param) || /^[1-9]-[1-7]$/.test(param) ? param : selected;

  const cabinets = CABINETS.map((cabinet) => {
    const cells = SHELVES.map((shelf) => {
      const code = `${cabinet}-${shelf}`;
      const n = (shelfMap.get(code) || []).length;
      return `<button type="button" class="shelf-cell level-${level(n)}" data-code="${code}"
        aria-pressed="false" aria-label="${esc(t('shelves.cell', cabinet, shelf, n))}">
        <span class="shelf-no" aria-hidden="true">${shelf}</span><span class="shelf-count" aria-hidden="true">${n}</span>
      </button>`;
    }).join('');
    return `<section class="cabinet"><h2>${esc(t('cabinet', cabinet))}</h2><div class="shelf-stack">${cells}</div></section>`;
  }).join('');

  const deskCount = (shelfMap.get('desk') || []).length;
  view.innerHTML = `
    <h1>${esc(t('shelves.title'))}</h1>
    <p class="hint">${esc(t('shelves.hint'))}</p>
    <div class="cabinets">${cabinets}</div>
    ${deskCount ? `<button type="button" class="shelf-cell desk-cell" data-code="desk" aria-pressed="false">
      ${esc(t('desk'))} <span class="muted">(${esc(t('books', deskCount))})</span></button>` : ''}
    <p class="hint">${esc(t('shelves.dvd'))}</p>
    <section class="shelf-detail" aria-live="polite"></section>`;

  detail = view.querySelector('.shelf-detail');
  const onClick = (e) => {
    const cell = e.target.closest('.shelf-cell');
    if (!cell) return;
    selected = cell.dataset.code;
    history.replaceState(null, '', `#/shelves/${selected}`);
    drawDetail(shelfMap, true);
  };
  view.addEventListener('click', onClick);
  drawDetail(shelfMap, Boolean(param));

  return () => {
    view.removeEventListener('click', onClick);
    detail = null;
  };
}

// Called when the hash changes while this page is open (for example the
// shelf badge on a book card, or the browser's back button).
export function update(param) {
  if (param && param !== selected) {
    selected = param;
    drawDetail(byShelf(), true);
  }
}
