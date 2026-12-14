// Wishlist: grouped by priority. Items already bought or already in the
// library are hidden unless the visitor asks to see them.

import { data } from '../data.js';
import { t } from '../i18n.js';
import { esc } from '../ui.js';

const PRIORITIES = ['high', 'medium', 'low'];
let showDone = false;

export const title = () => t('wish.title');

const isDone = (item) => item.bought || item.owned;

function wishItem(item, showPrices) {
  const tags = [];
  if (showPrices && item.price != null) tags.push(`<span class="price">${esc(t('wish.price', item.price))}</span>`);
  if (item.bought) tags.push(`<span class="status-tag">${esc(t('wish.bought'))}</span>`);
  else if (item.owned) tags.push(`<span class="status-tag">${esc(t('wish.owned'))}</span>`);
  return `<li class="book${isDone(item) ? ' done' : ''}">
    <p class="book-title" dir="auto">${esc(item.title)}</p>
    ${item.author ? `<p class="book-by" dir="auto">${esc(item.author)}</p>` : ''}
    ${tags.length ? `<p class="book-tags">${tags.join('')}</p>` : ''}
  </li>`;
}

export function render(view) {
  const showPrices = data.config.showWishlistPrices === true;
  const doneCount = data.wishlist.filter(isDone).length;

  view.innerHTML = `
    <h1>${esc(t('wish.title'))}</h1>
    <p class="intro">${esc(t('wish.intro'))}</p>
    ${showPrices ? `<p class="hint">${esc(t('wish.priceNote'))}</p>` : ''}
    ${doneCount ? `<label class="toggle"><input type="checkbox" id="show-done" ${showDone ? 'checked' : ''}>
      ${esc(t('wish.showDone', doneCount))}</label>` : ''}
    <div class="wish-groups"></div>`;

  const groups = view.querySelector('.wish-groups');
  const draw = () => {
    const html = PRIORITIES.map((priority) => {
      const items = data.wishlist.filter((i) => i.priority === priority && (showDone || !isDone(i)));
      if (!items.length) return '';
      return `<section class="wish-group ${priority}">
        <h2>${esc(t(`wish.${priority}`))} <span class="muted">(${esc(t('books', items.length))})</span></h2>
        <ol class="results">${items.map((i) => wishItem(i, showPrices)).join('')}</ol>
      </section>`;
    }).join('');
    groups.innerHTML = html || `<p class="status">${esc(t('wish.empty'))}</p>`;
  };

  view.querySelector('#show-done')?.addEventListener('change', (e) => {
    showDone = e.target.checked;
    draw();
  });
  draw();
}
