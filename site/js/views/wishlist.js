// Wishlist: grouped by priority or by publisher. Items already bought or already
// in the library are hidden unless the visitor asks to see them.

import { data } from '../data.js';
import { formatDate, lang, money, t } from '../i18n.js';
import { esc } from '../ui.js';

const PRIORITIES = ['high', 'medium', 'low'];
let showDone = false;
let groupBy = 'priority';

export const title = () => t('wish.title');

const isDone = (item) => item.bought || item.owned;

// The store's price in Egyptian pounds, at the rate in config.json, so it can be
// compared with the estimate. Null when there is no rate for its currency.
function inEgp(storePrice) {
  if (storePrice.currency === 'EGP') return storePrice.amount;
  const rate = (data.config.egpPer || {})[storePrice.currency];
  return rate ? Math.round((storePrice.amount * rate) / 10) * 10 : null;
}

function cover(item) {
  // Covers are linked from Neel wa Furat, never copied; no referrer is sent.
  return item.cover
    ? `<img class="cover" src="${esc(item.cover)}" alt="" loading="lazy" decoding="async"
         referrerpolicy="no-referrer" width="56" height="84" onerror="this.remove()">`
    : `<div class="cover drawn-cover tone-${PRIORITIES.indexOf(item.priority) + 1}" data-id="${esc(item.id)}"
         aria-hidden="true"><span dir="auto">${esc(item.title)}</span></div>`;
}

function wishItem(item, showPrices) {
  const prices = [];
  if (showPrices && item.price != null) {
    prices.push(`<span class="price" title="${esc(t('wish.estimateTitle'))}">${esc(t('wish.price', item.price))}</span>`);
  }
  const tags = [];
  if (item.store) {
    let label = t('store');
    let hint = t('storeTitle');
    if (showPrices && item.storePrice) {
      const egp = inEgp(item.storePrice);
      label += ` · ${money(item.storePrice.amount, item.storePrice.currency)}`;
      if (egp && item.storePrice.currency !== 'EGP') label += ` (${t('wish.approxEgp', egp)})`;
      if (item.storePrice.checked) hint = t('wish.checked', formatDate(item.storePrice.checked));
    }
    tags.push(`<a class="store-link" href="${esc(item.store)}" target="_blank" rel="noopener noreferrer"
      title="${esc(hint)}">${esc(label)} <span aria-hidden="true">↗</span></a>`);
  }
  if (groupBy === 'publisher') tags.push(`<span class="chip">${esc(t(`wish.${item.priority}`))}</span>`);
  if (item.bought) tags.push(`<span class="status-tag">${esc(t('wish.bought'))}</span>`);
  else if (item.owned) tags.push(`<span class="status-tag">${esc(t('wish.owned'))}</span>`);

  const meta = [];
  if (item.publisher && groupBy !== 'publisher') meta.push(`<span dir="auto">${esc(item.publisher)}</span>`);
  meta.push(...prices);

  return `<li class="book${isDone(item) ? ' done' : ''}">
    ${cover(item)}
    <p class="book-title" dir="auto">${esc(item.title)}</p>
    ${item.author ? `<p class="book-by" dir="auto">${esc(item.author)}</p>` : ''}
    ${meta.length ? `<p class="book-meta">${meta.join('<span aria-hidden="true"> · </span>')}</p>` : ''}
    ${tags.length ? `<p class="book-tags">${tags.join('')}</p>` : ''}
  </li>`;
}

function groups(items) {
  if (groupBy === 'publisher') {
    const byPublisher = new Map();
    for (const item of items) {
      const name = item.publisher || '';
      if (!byPublisher.has(name)) byPublisher.set(name, []);
      byPublisher.get(name).push(item);
    }
    const rank = (i) => PRIORITIES.indexOf(i.priority);
    const collator = new Intl.Collator(lang);
    return [...byPublisher]
      .sort(([a, x], [b, y]) => (!a) - (!b) || y.length - x.length || collator.compare(a, b))
      .map(([name, list]) => ({
        cls: 'publisher',
        heading: name ? `<span dir="auto">${esc(name)}</span>` : esc(t('wish.noPublisher')),
        items: list.sort((a, b) => rank(a) - rank(b)),
      }));
  }
  return PRIORITIES.map((priority) => ({
    cls: priority,
    heading: esc(t(`wish.${priority}`)),
    items: items.filter((i) => i.priority === priority),
  }));
}

export function render(view) {
  const showPrices = data.config.showWishlistPrices === true;
  const doneCount = data.wishlist.filter(isDone).length;

  view.innerHTML = `
    <h1>${esc(t('wish.title'))}</h1>
    <p class="intro">${esc(t('wish.intro'))}</p>
    ${showPrices ? `<p class="hint">${esc(t('wish.priceNote'))}</p>` : ''}
    <div class="wish-controls">
      <label>${esc(t('wish.groupBy'))}
        <select id="group-by">
          <option value="priority" ${groupBy === 'priority' ? 'selected' : ''}>${esc(t('wish.byPriority'))}</option>
          <option value="publisher" ${groupBy === 'publisher' ? 'selected' : ''}>${esc(t('wish.byPublisher'))}</option>
        </select>
      </label>
      ${doneCount ? `<label class="toggle"><input type="checkbox" id="show-done" ${showDone ? 'checked' : ''}>
        ${esc(t('wish.showDone', doneCount))}</label>` : ''}
    </div>
    <div class="wish-groups"></div>`;

  const box = view.querySelector('.wish-groups');
  const draw = () => {
    const items = data.wishlist.filter((i) => showDone || !isDone(i));
    const html = groups(items)
      .filter((g) => g.items.length)
      .map((g) => `<section class="wish-group ${g.cls}">
        <h2>${g.heading} <span class="muted">(${esc(t('books', g.items.length))})</span></h2>
        <ol class="results">${g.items.map((i) => wishItem(i, showPrices)).join('')}</ol>
      </section>`)
      .join('');
    box.innerHTML = html || `<p class="status">${esc(t('wish.empty'))}</p>`;
  };

  view.querySelector('#show-done')?.addEventListener('change', (e) => {
    showDone = e.target.checked;
    draw();
  });
  view.querySelector('#group-by').addEventListener('change', (e) => {
    groupBy = e.target.value;
    draw();
  });
  draw();
}
