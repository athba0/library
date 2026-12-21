// Wishlist: in the suggested buying order, or grouped by priority or by publisher.
// Each book shows its score out of 10, the evidence behind it, its estimated weight and, where
// Wikipedia has an article, a short excerpt. The weight line sums what is left to buy and counts
// the bags it fills, at a bag size the visitor sets. The build computes score and order (see
// build_data.recommend). Items already bought or already in the library are
// hidden unless the visitor asks to see them.

import { data } from '../data.js';
import { formatDate, lang, money, t } from '../i18n.js';
import { aboutBlock, bagField, bagsFor, esc, gramsOf, watchBagFields, weightTag } from '../ui.js';

const PRIORITIES = ['high', 'medium', 'low'];
let showDone = false;
let groupBy = 'order';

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
  const tone = PRIORITIES.indexOf(item.priority) + 1;
  return item.cover
    ? `<img class="cover" src="${esc(item.cover)}" alt="" loading="lazy" decoding="async"
         referrerpolicy="no-referrer" width="56" height="84" data-tone="${tone}" data-title="${esc(item.title)}">`
    : `<div class="cover drawn-cover tone-${tone}" data-id="${esc(item.id)}"
         aria-hidden="true"><span dir="auto">${esc(item.title)}</span></div>`;
}

function evidenceLabel(e) {
  const parts = [t(`ev.${e.src}`)];
  if (e.year) parts.push(String(e.year));
  if (e.result === 'winner' || e.result === 'shortlist' || e.result === 'longlist') parts.push(t(`wish.result.${e.result}`));
  if (e.rank) parts.push(t('wish.rank', e.rank));
  if (e.langs) parts.push(t('wish.langs', e.langs));
  return parts.join(' · ');
}

// Why the book is on the list: its prizes and lists, readers' rating and fit.
function whyBlock(item) {
  const lines = (item.evidence || []).map((e) => `<li>${esc(evidenceLabel(e))}</li>`);
  if (item.readers) {
    lines.push(`<li>${esc(t('wish.readers'))}: <bdi>${esc(t('rating', item.readers.avg))}</bdi>
      <span class="muted">(${esc(t('ratings', item.readers.count))})</span></li>`);
  }
  if (item.popular) {
    const when = item.popular.checked ? formatDate(item.popular.checked) : '';
    lines.push(`<li title="${esc(t('wish.popularTitle', when))}">${esc(t('wish.popular', item.popular.rank))}</li>`);
  }
  if (item.points?.fit) lines.push(`<li>${esc(t('wish.fit'))}</li>`);
  if (!item.evidence && !item.readers && !item.popular) lines.unshift(`<li class="muted">${esc(t('wish.noEvidence'))}</li>`);
  return `<details class="about why"><summary>${esc(t('wish.why'))}</summary><ul>${lines.join('')}</ul></details>`;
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
  if (groupBy !== 'priority') tags.push(`<span class="chip">${esc(t(`wish.${item.priority}`))}</span>`);
  if (item.bought) tags.push(`<span class="status-tag">${esc(t('wish.bought'))}</span>`);
  else if (item.owned) tags.push(`<span class="status-tag">${esc(t('wish.owned'))}</span>`);
  else if (item.availability) {
    // No edition is in stock at Neel wa Furat (see wish_store_details in build_data.py).
    const when = item.availability.checked ? formatDate(item.availability.checked) : '';
    tags.push(`<span class="status-tag sold-out" title="${esc(t('wish.unavailableTitle', when))}">${esc(t(`wish.${item.availability.status}`))}</span>`);
  }

  if (item.score != null) {
    tags.unshift(`<span class="score" title="${esc(t('wish.scoreTitle', item.points))}">${esc(t('wish.score', item.score))}</span>`);
  }
  if (item.readers) {
    tags.splice(1, 0, `<span class="rating" title="${esc(t('ratingSource'))}">${esc(t('rating', item.readers.avg))}
      <span class="muted">(${esc(t('ratings', item.readers.count))})</span></span>`);
  }

  const meta = [];
  if (item.publisher && groupBy !== 'publisher') meta.push(`<span dir="auto">${esc(item.publisher)}</span>`);
  if (item.pages) meta.push(`<span>${esc(t('pages', item.pages))}</span>`);
  if (item.weight) meta.push(weightTag(item));
  if (item.isbn) meta.push(`<span class="nowrap">${esc(t('isbn'))} <bdi>${esc(item.isbn)}</bdi></span>`);
  meta.push(...prices);

  const order = item.order ? `<span class="order" title="${esc(t('wish.orderTitle'))}">${esc(t('wish.order', item.order))}</span> ` : '';
  return `<li class="book${isDone(item) ? ' done' : ''}">
    ${cover(item)}
    <p class="book-title" dir="auto">${order}${esc(item.title)}</p>
    ${item.author ? `<p class="book-by" dir="auto">${esc(item.author)}</p>` : ''}
    ${meta.length ? `<p class="book-meta">${meta.join('<span aria-hidden="true"> · </span>')}</p>` : ''}
    ${tags.length ? `<p class="book-tags">${tags.join('')}</p>` : ''}
    ${whyBlock(item)}
    ${aboutBlock(item.about)}
  </li>`;
}

const byOrder = (a, b) => (a.order || 1e9) - (b.order || 1e9);

function groups(items) {
  if (groupBy === 'order') {
    return [{ cls: 'order', heading: '', items: [...items].sort(byOrder) }];
  }
  if (groupBy === 'publisher') {
    const byPublisher = new Map();
    for (const item of items) {
      const name = item.publisher || '';
      if (!byPublisher.has(name)) byPublisher.set(name, []);
      byPublisher.get(name).push(item);
    }
    const collator = new Intl.Collator(lang);
    return [...byPublisher]
      .sort(([a, x], [b, y]) => (!a) - (!b) || y.length - x.length || collator.compare(a, b))
      .map(([name, list]) => ({
        cls: 'publisher',
        heading: name ? `<span dir="auto">${esc(name)}</span>` : esc(t('wish.noPublisher')),
        items: list.sort(byOrder),
      }));
  }
  return PRIORITIES.map((priority) => ({
    cls: priority,
    heading: esc(t(`wish.${priority}`)),
    items: items.filter((i) => i.priority === priority).sort(byOrder),
  }));
}

export function render(view) {
  const showPrices = data.config.showWishlistPrices === true;
  const doneCount = data.wishlist.filter(isDone).length;

  view.innerHTML = `
    <h1>${esc(t('wish.title'))}</h1>
    <p class="intro">${esc(t('wish.intro'))}</p>
    <details class="criteria"><summary>${esc(t('wish.howTitle'))}</summary>
      ${t('wish.how').map((line) => `<p>${line}</p>`).join('')}
    </details>
    ${showPrices ? `<p class="hint">${esc(t('wish.priceNote'))}</p>` : ''}
    <div class="wish-controls">
      <label>${esc(t('wish.groupBy'))}
        <select id="group-by">
          <option value="order" ${groupBy === 'order' ? 'selected' : ''}>${esc(t('wish.byOrder'))}</option>
          <option value="priority" ${groupBy === 'priority' ? 'selected' : ''}>${esc(t('wish.byPriority'))}</option>
          <option value="publisher" ${groupBy === 'publisher' ? 'selected' : ''}>${esc(t('wish.byPublisher'))}</option>
        </select>
      </label>
      ${doneCount ? `<label class="toggle"><input type="checkbox" id="show-done" ${showDone ? 'checked' : ''}>
        ${esc(t('wish.showDone', doneCount))}</label>` : ''}
    </div>
    <div class="weight-box">
      <p><strong>${esc(t('weight.title'))}:</strong> <span class="weight-text"></span> ${bagField('size', 'bag-kg')}</p>
      <p class="hint weight-note"></p>
    </div>
    <div class="wish-groups"></div>`;

  const box = view.querySelector('.wish-groups');
  const drawWeight = () => {
    const left = data.wishlist.filter((i) => !isDone(i));
    const grams = gramsOf(left);
    const typical = left.filter((i) => i.weight?.basis === 'typical');
    view.querySelector('.weight-box').hidden = !grams;
    view.querySelector('.weight-text').textContent = t('weight.left', left.length, grams, bagsFor(grams));
    view.querySelector('.weight-note').textContent =
      `${t('weight.note')}${typical.length ? ` ${t('weight.typicalNote', typical.length, typical[0].weight.grams)}` : ''}`;
  };
  const groupCount = (items) => {
    const grams = gramsOf(items.filter((i) => !isDone(i)));
    return `${t('books', items.length)}${grams ? ` · ${t('weight.total', grams)}` : ''}`;
  };
  const draw = () => {
    const items = data.wishlist.filter((i) => showDone || !isDone(i));
    const html = groups(items)
      .filter((g) => g.items.length)
      .map((g) => `<section class="wish-group ${g.cls}">
        ${g.heading ? `<h2>${g.heading} <span class="muted">(${esc(groupCount(g.items))})</span></h2>` : ''}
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
  watchBagFields(view, drawWeight);
  drawWeight();
  draw();
}
