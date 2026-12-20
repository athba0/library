// Boots the site: loads the data, draws the header and routes between pages.
// Routes are hashes so the site works from any folder on GitHub Pages:
//   #/  #/own  #/next  #/wishlist  #/fair  #/fair/3  #/shelves  #/shelves/3-5  #/stats
//   #/isbn  #/isbn/3-5 (the shelf scan; not in the menu, linked from each shelf)

import { startCovers } from './covers.js';
import { data, load } from './data.js';
import { formatDate, lang, setLang, t } from './i18n.js';
import { offlineNote, startOffline } from './offline.js';
import { drawnOnError } from './ui.js';
import * as library from './views/library.js';
import * as own from './views/own.js';
import * as next from './views/next.js';
import * as wishlist from './views/wishlist.js';
import * as fair from './views/fair.js';
import * as isbn from './views/isbn.js';
import * as shelves from './views/shelves.js';
import * as stats from './views/stats.js';

const ROUTES = { '': library, own, next, wishlist, fair, shelves, stats, isbn };
const NAV = [
  ['', 'nav.library'],
  ['own', 'nav.own'],
  ['next', 'nav.next'],
  ['wishlist', 'nav.wishlist'],
  ['fair', 'nav.fair'],
  ['shelves', 'nav.shelves'],
  ['stats', 'nav.stats'],
];

const view = document.getElementById('view');
let cleanup = null;
let current = null;

function siteTitle() {
  const title = data.config.siteTitle;
  return typeof title === 'object' ? title[lang] : title || t('nav.library');
}

function drawChrome() {
  setLang(lang);
  document.querySelector('.skip').textContent = t('skip');
  document.querySelector('.brand').textContent = siteTitle();

  const toggle = document.querySelector('.lang-toggle');
  toggle.textContent = t('switchLang');
  toggle.lang = lang === 'ar' ? 'en' : 'ar';
  toggle.setAttribute('aria-label', t('switchLangLabel'));

  const nav = document.querySelector('.tabs');
  nav.setAttribute('aria-label', t('sections'));
  nav.querySelector('ul').innerHTML = NAV.filter(([name]) => name !== 'shelves' || data.config.showShelves !== false)
    .map(([name, key]) => `<li><a href="#/${name}" data-route="${name}">${t(key)}</a></li>`)
    .join('');

  drawFooter();
}

// When the data was last built, and whether the site will open offline.
function drawFooter() {
  const parts = [data.updated ? t('updated', formatDate(data.updated)) : '', offlineNote()];
  document.querySelector('.site-footer').textContent = parts.filter(Boolean).join(' · ');
}

function parseHash() {
  const match = location.hash.match(/^#\/([^/]*)\/?(.*)$/);
  return match ? { name: match[1], param: decodeURIComponent(match[2]) } : { name: '', param: '' };
}

function route({ force = false } = {}) {
  if (location.hash && !location.hash.startsWith('#/')) return; // e.g. the skip link
  let { name, param } = parseHash();
  if (!(name in ROUTES) || (name === 'shelves' && data.config.showShelves === false)) name = '';
  const page = ROUTES[name];

  if (page === current && !force && page.update) {
    page.update(param);
    return;
  }
  if (cleanup) cleanup();
  current = page;
  cleanup = page.render(view, param) || null;

  document.title = `${page.title()} · ${siteTitle()}`;
  document.querySelectorAll('.tabs a').forEach((a) => {
    if (a.dataset.route === name) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
}

function onNavigate() {
  const before = current;
  route();
  if (current !== before) {
    window.scrollTo(0, 0);
    if (!view.contains(document.activeElement)) view.focus({ preventScroll: true });
  }
}

async function boot() {
  startOffline(drawFooter);
  drawnOnError(view);
  drawChrome();
  view.innerHTML = `<p class="status">${t('loading')}</p>`;
  try {
    await load();
  } catch (error) {
    console.error(error);
    view.innerHTML = `<p class="status error">${t('loadError')}</p>`;
    return;
  }
  drawChrome();
  startCovers(view);
  route({ force: true });
  window.addEventListener('hashchange', onNavigate);

  document.querySelector('.lang-toggle').addEventListener('click', () => {
    setLang(lang === 'ar' ? 'en' : 'ar');
    drawChrome();
    route({ force: true });
  });
}

boot();
