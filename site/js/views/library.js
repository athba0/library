// Library (home): search, filters, sorting and the full list of books.

import { CABINETS, cabinetOf, data, ratingScore } from '../data.js';
import { fmt, t } from '../i18n.js';
import { matches, queryTokens } from '../normalize.js';
import { bilingualCategory, bookItem, esc, lazyList } from '../ui.js';

// Kept between visits to the page, so going back to the list keeps the filters.
const state = { q: '', categories: new Set(), language: 'all', cabinet: 'all', sort: 'shelf' };

const collator = new Intl.Collator(['ar', 'en'], { sensitivity: 'base', numeric: true });
const sorted = {};

function ordered(sort) {
  if (sort === 'shelf') return data.books; // books.json is in shelf order
  if (!sorted[sort]) {
    const byTitle = (a, b) => collator.compare(a.title, b.title);
    const byAuthor = (a, b) => (!a.author - !b.author) || collator.compare(a.author || '', b.author || '') || byTitle(a, b);
    const byRating = (a, b) => ratingScore(b) - ratingScore(a) || byTitle(a, b);
    sorted[sort] = [...data.books].sort({ title: byTitle, author: byAuthor, rating: byRating }[sort] || byTitle);
  }
  return sorted[sort];
}

function results() {
  const tokens = queryTokens(state.q);
  return ordered(state.sort).filter(
    (b) =>
      (!tokens.length || matches(b.key, tokens)) &&
      (!state.categories.size || state.categories.has(b.category || '')) &&
      (state.language === 'all' || b.lang === state.language) &&
      (state.cabinet === 'all' || cabinetOf(b) === state.cabinet),
  );
}

function categoryOptions() {
  const counts = new Map();
  for (const b of data.books) counts.set(b.category || '', (counts.get(b.category || '') || 0) + 1);
  return [...counts]
    .sort((a, b) => b[1] - a[1])
    .map(
      ([category, n]) => `<li><label>
        <input type="checkbox" value="${esc(category)}" ${state.categories.has(category) ? 'checked' : ''}>
        <span>${esc(bilingualCategory(category))}</span> <span class="muted">${fmt(n)}</span>
      </label></li>`,
    )
    .join('');
}

function option(value, label, selected) {
  return `<option value="${esc(value)}"${value === selected ? ' selected' : ''}>${esc(label)}</option>`;
}

export const title = () => t('library.title');

export function render(view) {
  const showShelves = data.config.showShelves !== false;
  const cabinets = [option('all', t('filter.all'), state.cabinet)]
    .concat(CABINETS.map((c) => option(c, t('cabinet', c), state.cabinet)))
    .concat(option('desk', t('desk'), state.cabinet))
    .join('');

  view.innerHTML = `
    <h1 class="visually-hidden">${esc(t('library.title'))}</h1>
    <div class="search">
      <label for="q">${esc(t('library.search'))}</label>
      <input id="q" type="search" autocomplete="off" spellcheck="false" enterkeyhint="search"
             dir="auto" aria-describedby="q-hint" value="${esc(state.q)}">
      <p id="q-hint" class="hint">${esc(t('searchHint'))}</p>
    </div>
    <div class="filters">
      <details class="category-filter">
        <summary>${esc(t('filter.category'))} <span class="pill" hidden></span></summary>
        <div class="category-panel">
          <ul class="category-list">${categoryOptions()}</ul>
          <button type="button" class="link-button clear-categories">${esc(t('filter.clear'))}</button>
        </div>
      </details>
      <label class="field">${esc(t('filter.language'))}
        <select id="f-language">
          ${option('all', t('filter.all'), state.language)}
          ${option('ar', t('lang.ar'), state.language)}
          ${option('en', t('lang.en'), state.language)}
        </select>
      </label>
      ${showShelves ? `<label class="field">${esc(t('filter.cabinet'))}<select id="f-cabinet">${cabinets}</select></label>` : ''}
      <label class="field">${esc(t('sort.label'))}
        <select id="f-sort">
          ${showShelves ? option('shelf', t('sort.shelf'), state.sort) : ''}
          ${option('title', t('sort.title'), state.sort)}
          ${option('author', t('sort.author'), state.sort)}
          ${data.books.some((b) => b.rating) ? option('rating', t('sort.rating'), state.sort) : ''}
        </select>
      </label>
    </div>
    <p class="count" role="status"></p>
    <ol class="results"></ol>
    <div class="sentinel" aria-hidden="true"></div>`;

  if (!showShelves && state.sort === 'shelf') state.sort = 'title';
  const count = view.querySelector('.count');
  const pill = view.querySelector('.pill');
  const list = lazyList(view.querySelector('.results'), view.querySelector('.sentinel'), (b) => bookItem(b));

  const update = () => {
    const found = results();
    const total = data.books.length;
    count.textContent = found.length
      ? found.length === total ? t('books', total) : `${t('books', found.length)} ${t('ofTotal', total)}`
      : t('noResults');
    pill.hidden = !state.categories.size;
    pill.textContent = fmt(state.categories.size);
    list.set(found);
  };

  view.querySelector('#q').addEventListener('input', (e) => {
    state.q = e.target.value;
    update();
  });
  view.querySelector('.category-list').addEventListener('change', (e) => {
    if (e.target.checked) state.categories.add(e.target.value);
    else state.categories.delete(e.target.value);
    update();
  });
  view.querySelector('.clear-categories').addEventListener('click', () => {
    state.categories.clear();
    view.querySelectorAll('.category-list input').forEach((box) => (box.checked = false));
    update();
  });
  for (const [id, key] of [['#f-language', 'language'], ['#f-cabinet', 'cabinet'], ['#f-sort', 'sort']]) {
    view.querySelector(id)?.addEventListener('change', (e) => {
      state[key] = e.target.value;
      update();
    });
  }

  update();
  return () => list.disconnect();
}
