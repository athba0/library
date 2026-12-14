// Stats: totals, the Arabic/English split, books per category and top authors.
// Each chart is one series, so it is a single-hue bar list with the value
// printed beside every bar (no legend needed, no colour-only meaning).

import { data } from '../data.js';
import { fmt, t } from '../i18n.js';
import { normalize } from '../normalize.js';
import { categoryLabel, esc } from '../ui.js';

const TOP_AUTHORS = 15;

export const title = () => t('stats.title');

// "د. فلان" and "فلان" are one author; so are spellings that differ only in
// hamza, taa marbuta, alef maqsura or diacritics.
const authorKey = (name) => normalize(name.replace(/^(?:\S{1,4}\.\s*)+/, '')).replace(/\s+/g, ' ').trim();

function countAuthors(books) {
  const byKey = new Map();
  for (const b of books) {
    for (const name of (b.author || '').split(/[،,]/).map((s) => s.trim()).filter(Boolean)) {
      const key = authorKey(name);
      if (!key) continue;
      const entry = byKey.get(key) || { n: 0, spellings: new Map() };
      entry.n += 1;
      entry.spellings.set(name, (entry.spellings.get(name) || 0) + 1);
      byKey.set(key, entry);
    }
  }
  return [...byKey.values()].map(({ n, spellings }) => ({
    label: [...spellings].sort((a, b) => b[1] - a[1])[0][0],
    n,
  }));
}

function countBy(books, keyOf) {
  const counts = new Map();
  for (const b of books) counts.set(keyOf(b), (counts.get(keyOf(b)) || 0) + 1);
  return counts;
}

function barList(rows, { auto = false } = {}) {
  const max = Math.max(1, ...rows.map((r) => r.n));
  return `<ol class="bars">${rows
    .map(
      (r) => `<li>
        <span class="bar-label"${auto ? ' dir="auto"' : ''}>${esc(r.label)}</span>
        <span class="bar-track" aria-hidden="true"><span class="bar" style="inline-size:${((r.n / max) * 100).toFixed(1)}%"></span></span>
        <span class="bar-value">${esc(r.value ?? fmt(r.n))}</span>
      </li>`,
    )
    .join('')}</ol>`;
}

export function render(view) {
  const books = data.books;
  const total = books.length;
  const authors = countAuthors(books).sort((a, b) => b.n - a.n);
  const publishers = new Set(books.filter((b) => b.publisher).map((b) => normalize(b.publisher).replace(/\s+/g, ' ').trim()));
  const categories = countBy(books, (b) => b.category || '');
  const languages = countBy(books, (b) => b.lang);

  const tiles = [
    [total, 'stats.books'],
    [authors.length, 'stats.authors'],
    [publishers.size, 'stats.publishers'],
    [[...categories.keys()].filter(Boolean).length, 'stats.categories'],
  ];
  const languageRows = ['ar', 'en'].map((code) => {
    const n = languages.get(code) || 0;
    return { label: t(`lang.${code}`), n, value: t('stats.share', n, Math.round((n / total) * 100)) };
  });
  const categoryRows = [...categories]
    .sort((a, b) => b[1] - a[1])
    .map(([category, n]) => ({ label: categoryLabel(category), n }));

  view.innerHTML = `
    <h1>${esc(t('stats.title'))}</h1>
    <ul class="tiles">${tiles
      .map(([n, key]) => `<li><span class="tile-number">${fmt(n)}</span> <span class="tile-label">${esc(t(key))}</span></li>`)
      .join('')}</ul>
    <section class="chart">
      <h2>${esc(t('stats.languages'))}</h2>
      ${barList(languageRows)}
    </section>
    <section class="chart">
      <h2>${esc(t('stats.perCategory'))}</h2>
      ${barList(categoryRows)}
    </section>
    <section class="chart">
      <h2>${esc(t('stats.topAuthors'))}</h2>
      ${barList(authors.slice(0, TOP_AUTHORS), { auto: true })}
    </section>`;
}
