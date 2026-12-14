// "Do I own it?": one big search box with an instant yes or no. Made to be
// bookmarked on a phone and used at a book fair or before buying a gift.

import { data } from '../data.js';
import { t } from '../i18n.js';
import { matches, normalize, queryTokens } from '../normalize.js';
import { bookItem, esc } from '../ui.js';

const LIMIT = 30;
let query = '';
let wishKeys = null;

export const title = () => t('own.title');

function onWishlist(tokens) {
  wishKeys ??= data.wishlist.map((w) => ({ w, key: normalize(`${w.title} ${w.author || ''}`) }));
  return wishKeys.some(({ w, key }) => !w.owned && !w.bought && matches(key, tokens));
}

export function render(view) {
  view.innerHTML = `
    <h1>${esc(t('own.title'))}</h1>
    <div class="search big">
      <label for="own-q">${esc(t('own.label'))}</label>
      <input id="own-q" type="search" autocomplete="off" spellcheck="false" enterkeyhint="search"
             dir="auto" aria-describedby="own-hint" value="${esc(query)}">
      <p id="own-hint" class="hint">${esc(t('searchHint'))}</p>
    </div>
    <div class="verdict" role="status"></div>
    <ol class="results"></ol>`;

  const input = view.querySelector('#own-q');
  const verdict = view.querySelector('.verdict');
  const list = view.querySelector('.results');

  const update = () => {
    const tokens = queryTokens(query);
    if (!tokens.length) {
      verdict.className = 'verdict';
      verdict.innerHTML = '';
      list.innerHTML = '';
      return;
    }
    const found = data.books.filter((b) => matches(b.key, tokens));
    if (found.length) {
      verdict.className = 'verdict yes';
      verdict.innerHTML = `<p class="verdict-head"><span aria-hidden="true">✓</span> ${esc(t('own.yes'))}</p>
        <p>${esc(t('books', found.length))}</p>`;
      list.innerHTML =
        found.slice(0, LIMIT).map((b) => bookItem(b, { compact: true })).join('') +
        (found.length > LIMIT ? `<li class="more">${esc(t('own.more', found.length - LIMIT))}</li>` : '');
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
  update();
  input.focus();
}
