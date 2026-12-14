// Read next: the unread books, best rated first, and a random pick for when
// the ratings don't help. A book counts as read when its Read box is ticked
// in the Sheet (published only if config.showReadStatus is on).

import { data, ratingScore } from '../data.js';
import { fmt, t } from '../i18n.js';
import { bilingualCategory, bookItem, esc, lazyList } from '../ui.js';

const state = { language: 'all', category: 'all' };

export const title = () => t('next.title');

function option(value, label, selected) {
  return `<option value="${esc(value)}"${value === selected ? ' selected' : ''}>${esc(label)}</option>`;
}

// One entry per work: copies and the later volumes of a set share its key.
function unreadWorks() {
  const seen = new Set();
  return data.books.filter((b) => {
    if (b.read || seen.has(b.key)) return false;
    seen.add(b.key);
    return true;
  });
}

export function render(view) {
  const works = unreadWorks();
  const anyRead = data.books.some((b) => b.read);
  const counts = new Map();
  for (const b of works) counts.set(b.category || '', (counts.get(b.category || '') || 0) + 1);
  const categories = [option('all', t('filter.all'), state.category)]
    .concat([...counts].sort((a, b) => b[1] - a[1])
      .map(([c, n]) => option(c, `${bilingualCategory(c)} (${fmt(n)})`, state.category)))
    .join('');

  view.innerHTML = `
    <h1>${esc(t('next.title'))}</h1>
    <p class="intro">${esc(t('next.intro'))}</p>
    ${anyRead ? '' : `<p class="hint">${esc(t('next.noneRead'))}</p>`}
    <div class="filters next-filters">
      <label class="field">${esc(t('filter.language'))}
        <select id="n-language">
          ${option('all', t('filter.all'), state.language)}
          ${option('ar', t('lang.ar'), state.language)}
          ${option('en', t('lang.en'), state.language)}
        </select>
      </label>
      <label class="field">${esc(t('filter.category'))}<select id="n-category">${categories}</select></label>
      <div class="pick">
        <button type="button" class="pick-button">${esc(t('next.random'))}</button>
        <p class="hint">${esc(t('next.randomHint'))}</p>
      </div>
    </div>
    <ol class="results pick-result" aria-live="polite"></ol>
    <p class="count" role="status"></p>
    <ol class="results numbered"></ol>
    <div class="sentinel" aria-hidden="true"></div>`;

  const count = view.querySelector('.count');
  const picked = view.querySelector('.pick-result');
  const list = lazyList(view.querySelector('.numbered'), view.querySelector('.sentinel'), (b) => bookItem(b));

  const chosen = () => works.filter(
    (b) => (state.language === 'all' || b.lang === state.language) &&
      (state.category === 'all' || (b.category || '') === state.category),
  );

  const update = () => {
    const pool = chosen();
    const rated = pool.filter((b) => b.rating).sort((a, b) => ratingScore(b) - ratingScore(a));
    count.textContent = rated.length ? t('next.count', rated.length, pool.length) : t('next.empty');
    picked.innerHTML = '';
    list.set(rated);
  };

  view.querySelector('.pick-button').addEventListener('click', () => {
    const pool = chosen();
    picked.innerHTML = pool.length ? bookItem(pool[Math.floor(Math.random() * pool.length)]) : '';
  });
  for (const [id, key] of [['#n-language', 'language'], ['#n-category', 'category']]) {
    view.querySelector(id).addEventListener('change', (e) => {
      state[key] = e.target.value;
      update();
    });
  }

  update();
  return () => list.disconnect();
}
