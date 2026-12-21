// Book fair: a walking route through the Cairo book fair to collect the wishlist, one stop
// per publisher's stand. The Sheet's Wishlist columns «Fair stand» and «Fair stop» place each
// wish (item.fair, see read_fair in build_data.py); site/data/fair.json holds the hall maps,
// in the PDF points of the fair's own plans, and the stands' names.
//   #/fair      the first hall with a stop
//   #/fair/3    hall 3
// Ticks are the visitor's own, kept in this browser only. The weight line sums what is left on
// the route (at the priorities shown) and what the ticked books weigh, and says whether the bags
// the visitor has (size and number set on the page, ui.js bagField) hold the rest.

import { data, loadFair } from '../data.js';
import { formatDate, lang, t } from '../i18n.js';
import { matches, normalize, queryTokens } from '../normalize.js';
import { bagField, bagKg, bagsFor, bagsHave, esc, gramsOf, watchBagFields, weightTag } from '../ui.js';

const STORAGE_KEY = 'library.fair';
const PRIORITIES = ['high', 'medium', 'low'];
let ticks = new Set();
try {
  ticks = new Set(JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]'));
} catch {
  // no storage: ticks last until the page is closed
}
// Which priorities the route shows (all three unless the visitor narrows it), kept in this browser.
const SHOWN_KEY = 'library.fair.priorities';
let shown = new Set(PRIORITIES);
try {
  const saved = JSON.parse(localStorage.getItem(SHOWN_KEY) || 'null');
  if (Array.isArray(saved) && saved.some((p) => PRIORITIES.includes(p))) shown = new Set(saved.filter((p) => PRIORITIES.includes(p)));
} catch {
  // keep all three
}
let query = '';
let hall = null;
let map = null;
let root = null;
let pending = null; // a stop to bring into view after the next draw

export const title = () => t('fair.title');

const isDone = (item) => item.bought || item.owned || ticks.has(item.id);
const byPriority = (a, b) =>
  PRIORITIES.indexOf(a.priority) - PRIORITIES.indexOf(b.priority) || (a.order || 1e9) - (b.order || 1e9);

function saveTicks() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...ticks]));
  } catch {
    // ignore: storage may be full or turned off
  }
}

// Stops in route order, each with its stand and the wishes bought there. A stop whose books are
// all of priorities the visitor has hidden drops out, and the path goes straight to the next.
function routeStops(all = false) {
  const stops = new Map();
  for (const item of data.wishlist) {
    const f = item.fair;
    if (!f || !f.stop || (!all && !shown.has(item.priority))) continue;
    if (!stops.has(f.stop)) stops.set(f.stop, { n: f.stop, stand: f.stand, hall: f.hall, ask: false, items: [] });
    const stop = stops.get(f.stop);
    stop.items.push(item);
    stop.ask ||= Boolean(f.ask);
  }
  return [...stops.values()].sort((a, b) => a.n - b.n).map((s) => ({ ...s, items: s.items.sort(byPriority) }));
}

const absentItems = () =>
  data.wishlist.filter((i) => i.fair?.absent && !i.bought && !i.owned && shown.has(i.priority)).sort(byPriority);

function saveShown() {
  try {
    localStorage.setItem(SHOWN_KEY, JSON.stringify([...shown]));
  } catch {
    // ignore
  }
}

const standOf = (code) => map.stands[code] || {};
const standName = (stop) => standOf(stop.stand).name || stop.stand;
const center = (r) => [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2];

function priorityChip(item) {
  return `<span class="chip pri-${esc(item.priority)}">${esc(t(`fair.pri.${item.priority}`))}</span>`;
}

function bookRow(item) {
  const showPrices = data.config.showWishlistPrices === true;
  const tags = [priorityChip(item)];
  if (item.fair.edition) tags.push(`<span class="chip edition" dir="auto">${esc(t('fair.otherEdition', item.fair.edition))}</span>`);
  if (item.bought) tags.push(`<span class="status-tag">${esc(t('wish.bought'))}</span>`);
  else if (item.availability) tags.push(`<span class="status-tag sold-out">${esc(t('fair.soldOutOnline'))}</span>`);
  const price = (showPrices && item.price != null ? `<span class="price">${esc(t('wish.price', item.price))}</span>` : '')
    + weightTag(item);
  const locked = item.bought || item.owned;
  return `<li class="${isDone(item) ? 'done' : ''}" data-id="${esc(item.id)}">
    <label>
      <input type="checkbox" data-id="${esc(item.id)}" ${isDone(item) ? 'checked' : ''} ${locked ? 'disabled' : ''}>
      <span class="fair-book">
        <span class="book-title" dir="auto">${esc(item.title)}</span>
        ${item.author ? `<span class="book-by" dir="auto">${esc(item.author)}</span>` : ''}
        <span class="book-tags">${tags.join('')}${price}</span>
      </span>
    </label>
  </li>`;
}

function stopCard(stop) {
  const stand = standOf(stop.stand);
  const done = stop.items.every(isDone);
  return `<article class="fair-stop${done ? ' done' : ''}" id="stop-${stop.n}" data-n="${stop.n}">
    <h3><span class="stop-no" aria-label="${esc(t('fair.stop', stop.n))}">${stop.n}</span>
      <bdi class="stand-code">${esc(stop.stand)}</bdi>
      <span dir="auto">${esc(standName(stop))}</span></h3>
    <p class="muted">${esc(t('books', stop.items.length))} · ${esc(t('weight.total', gramsOf(stop.items)))}${stand.shared ? ` · ${esc(t('fair.shared'))} <span dir="auto">${esc(stand.shared)}</span>` : ''}</p>
    ${stop.ask ? `<p class="fair-ask">${esc(t('fair.ask'))}${stand.ask ? `: <span dir="auto">${esc(stand.ask)}</span>` : ''}</p>` : ''}
    <ul class="fair-books">${stop.items.map(bookRow).join('')}</ul>
  </article>`;
}

function mapSvg(h, stops) {
  const [x0, y0, x1, y1] = h.crop;
  const placed = stops.filter((s) => standOf(s.stand).rect);
  let path = `M${h.start[0]},${h.start[1]}`;
  let prev = h.start;
  for (const s of placed) {
    const p = center(standOf(s.stand).rect);
    path += ` L${p[0]},${prev[1]} L${p[0]},${p[1]}`; // along the aisles: across, then up or down
    prev = p;
  }
  const rects = placed.map((s) => {
    const r = standOf(s.stand).rect;
    return `<rect class="fair-stand" data-n="${s.n}" x="${r[0]}" y="${r[1]}" width="${r[2] - r[0]}" height="${r[3] - r[1]}"/>`;
  });
  const pins = placed.map((s) => {
    const [cx, cy] = center(standOf(s.stand).rect);
    return `<g class="fair-pin" data-n="${s.n}" tabindex="0" role="button"
      aria-label="${esc(`${t('fair.stop', s.n)} · ${s.stand} · ${standName(s)}`)}">
      <circle cx="${cx}" cy="${cy}" r="16"/><text x="${cx}" y="${cy}">${s.n}</text></g>`;
  });
  return `<svg viewBox="${x0} ${y0} ${x1 - x0} ${y1 - y0}" role="img" aria-label="${esc(t('fair.mapLabel', h.hall))}">
    <image href="${esc(h.image)}" x="${x0}" y="${y0}" width="${x1 - x0}" height="${y1 - y0}"/>
    ${rects.join('')}
    <path class="fair-path" d="${path}"/>
    <text class="fair-door" x="${h.start[0]}" y="${h.start[1] - 6}">${esc(t('fair.start'))}</text>
    ${pins.join('')}
  </svg>`;
}

function hallView(h, stops) {
  const items = stops.flatMap((s) => s.items);
  const counts = PRIORITIES.filter((p) => shown.has(p)).map((p) => `${t(`fair.pri.${p}`)} ${items.filter((i) => i.priority === p).length}`);
  return `<div class="fair-hall">
    <div class="fair-map">
      <h2>${esc(t('fair.hall', h.hall))}</h2>
      <p class="muted">${esc(t('fair.stops', stops.length))} · ${esc(t('books', items.length))} · ${esc(counts.join(' · '))}
        · ${esc(t('weight.total', gramsOf(items)))}</p>
      <div class="fair-scroller">${mapSvg(h, stops)}</div>
      <button type="button" class="link-button fair-zoom" aria-pressed="false">${esc(t('fair.zoomIn'))}</button>
    </div>
    <div class="fair-stops">${stops.map(stopCard).join('')}</div>
  </div>`;
}

function searchView(stops) {
  const tokens = queryTokens(query);
  const on = [];
  for (const stop of stops) {
    for (const item of stop.items) {
      if (matches(normalize(`${item.title} ${item.author || ''} ${standName(stop)} ${stop.stand}`), tokens)) on.push({ stop, item });
    }
  }
  const off = absentItems().filter((i) => matches(normalize(`${i.title} ${i.author || ''} ${i.publisher || ''}`), tokens));
  const rows = [
    ...on.map(({ stop, item }) => `<li class="fair-hit">
      <a class="stand-button" href="#/fair/${stop.hall}" data-go="${stop.n}"><bdi>${esc(stop.stand)}</bdi></a>
      <span><span class="book-title" dir="auto">${esc(item.title)}</span> ${priorityChip(item)}
        <span class="book-by" dir="auto">${esc(item.author || '')}</span>
        <span class="muted">${esc(t('fair.where', stop.hall, stop.n))} · <span dir="auto">${esc(standName(stop))}</span></span></span></li>`),
    ...off.map((item) => `<li class="fair-hit">
      <span class="status-tag sold-out">${esc(t('fair.notHere'))}</span>
      <span><span class="book-title" dir="auto">${esc(item.title)}</span> ${priorityChip(item)}
        <span class="book-by" dir="auto">${esc(item.author || '')}${item.publisher ? ` · ${esc(item.publisher)}` : ''}</span></span></li>`),
  ];
  return `<h2>${esc(rows.length ? t('fair.results') : t('fair.noResults'))}</h2><ul class="fair-hits">${rows.join('')}</ul>`;
}

function absentView() {
  const items = absentItems();
  if (!items.length) return '';
  const groups = new Map();
  for (const item of items) {
    const name = item.publisher || '';
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(item);
  }
  const counts = PRIORITIES.filter((p) => shown.has(p)).map((p) => `${t(`fair.pri.${p}`)} ${items.filter((i) => i.priority === p).length}`);
  return `<h2>${esc(t('fair.absentTitle', items.length))}</h2>
    <p class="muted">${esc(counts.join(' · '))} · ${esc(t('weight.total', gramsOf(items)))}</p>
    <p class="hint">${esc(t('fair.absentIntro'))}</p>
    <div class="fair-absent-groups">${[...groups]
      .sort(([a, x], [b, y]) => (!a) - (!b) || y.length - x.length)
      .map(([name, list]) => `<div class="fair-absent-group">
        <h3 dir="auto">${esc(name || t('wish.noPublisher'))} <span class="muted">(${list.length})</span></h3>
        <ul>${list.map((i) => `<li>${i.store
          ? `<a href="${esc(i.store)}" target="_blank" rel="noopener noreferrer" dir="auto">${esc(i.title)}</a>`
          : `<span dir="auto">${esc(i.title)}</span>`} ${priorityChip(i)}
          <span class="book-by" dir="auto">${esc(i.author || '')}</span></li>`).join('')}</ul></div>`).join('')}</div>`;
}

// What is left on the route at the priorities shown, and what the ticked books weigh (books
// bought or owned before the fair are not in the bags).
function drawWeight() {
  if (!root || !map) return;
  const left = routeStops().flatMap((s) => s.items).filter((i) => !isDone(i));
  const carried = data.wishlist.filter((i) => ticks.has(i.id) && !i.bought && !i.owned);
  const grams = gramsOf(left);
  const inBags = gramsOf(carried);
  const room = bagsHave() * bagKg() * 1000 - inBags; // what the bags still hold, in grams
  root.querySelector('.fair-weight').hidden = !left.length && !carried.length;
  root.querySelector('.fair-weight .weight-text').textContent = t('weight.fairLeft', left.length, grams, bagsFor(grams));
  const status = [];
  if (carried.length) status.push(t('weight.carried', carried.length, inBags));
  if (grams && grams <= room) status.push(t('weight.enough', room - grams));
  else if (grams) status.push(t('weight.need', Math.ceil((grams - Math.max(room, 0)) / (bagKg() * 1000))));
  root.querySelector('.weight-carried').textContent = status.join(' ');
}

function draw() {
  if (!root || !map) return;
  drawWeight();
  const everything = routeStops(true).flatMap((s) => s.items);
  root.querySelector('.fair-filter').innerHTML = `<span id="fair-pri-label">${esc(t('fair.priority'))}</span>
    ${PRIORITIES.map((p) => `<button type="button" class="pri-toggle pri-${p}" data-pri="${p}" aria-pressed="${shown.has(p)}">
      ${esc(t(`fair.pri.${p}`))} <span class="muted">${everything.filter((i) => i.priority === p && !isDone(i)).length}</span></button>`).join('')}`;
  const stops = routeStops();
  const halls = map.halls.filter((h) => stops.some((s) => s.hall === h.hall));
  if (!stops.length) {
    root.querySelector('.fair-summary').textContent = '';
    root.querySelector('.fair-tabs').innerHTML = '';
    root.querySelector('.fair-none').textContent = '';
    root.querySelector('.fair-body').innerHTML = `<p class="status">${esc(t('fair.empty'))}</p>`;
    root.querySelector('.fair-absent').innerHTML = absentView();
    return;
  }
  if (!halls.some((h) => h.hall === hall)) hall = halls[0].hall;

  const all = stops.flatMap((s) => s.items);
  root.querySelector('.fair-summary').textContent =
    `${t('fair.route', stops.length, halls.length)} ${t('fair.left', all.filter((i) => !isDone(i)).length, all.length)}`;
  root.querySelector('.fair-tabs').innerHTML = halls.map((h) => {
    const items = stops.filter((s) => s.hall === h.hall).flatMap((s) => s.items);
    return `<li><a href="#/fair/${h.hall}" ${h.hall === hall && !query ? 'aria-current="page"' : ''}>${esc(t('fair.hall', h.hall))}
      <span class="muted">${items.filter(isDone).length}/${items.length}</span></a></li>`;
  }).join('');
  const missing = map.halls.filter((h) => !halls.includes(h)).map((h) => t('fair.hall', h.hall));
  root.querySelector('.fair-none').textContent = !missing.length ? ''
    : t(shown.size === PRIORITIES.length ? 'fair.noneIn' : 'fair.noneInShown', missing.join(t('fair.and')));

  const body = root.querySelector('.fair-body');
  if (queryTokens(query).length) {
    body.innerHTML = searchView(stops);
  } else {
    const h = halls.find((x) => x.hall === hall);
    body.innerHTML = hallView(h, stops.filter((s) => s.hall === hall));
  }
  root.querySelector('.fair-absent').innerHTML = absentView();
  if (pending) {
    const n = pending;
    pending = null;
    focusStop(n, true);
  }
}

function focusStop(n, scroll) {
  root.querySelectorAll('.on').forEach((el) => el.classList.remove('on'));
  root.querySelectorAll(`[data-n="${n}"]`).forEach((el) => el.classList.add('on'));
  const card = root.querySelector(`#stop-${n}`);
  if (scroll && card) card.scrollIntoView({ block: 'start' });
}

export function render(view, param) {
  root = view;
  hall = Number(param) || null;
  view.innerHTML = `
    <h1>${esc(t('fair.title'))}</h1>
    <p class="intro fair-intro"></p>
    <p class="hint fair-summary"></p>
    <div class="weight-box fair-weight">
      <p><strong>${esc(t('weight.title'))}:</strong> <span class="weight-text"></span>
        ${bagField('size', 'fair-bag-kg')} ${bagField('have', 'fair-bags-have')}</p>
      <p class="hint weight-carried"></p>
    </div>
    <div class="search">
      <label for="fair-q" class="visually-hidden">${esc(t('fair.search'))}</label>
      <input id="fair-q" type="search" autocomplete="off" spellcheck="false" dir="auto"
             placeholder="${esc(t('fair.search'))}" value="${esc(query)}">
    </div>
    <div class="fair-filter" role="group" aria-labelledby="fair-pri-label"></div>
    <nav aria-label="${esc(t('fair.halls'))}"><ul class="fair-tabs"></ul></nav>
    <p class="hint fair-none"></p>
    <div class="fair-body"><p class="status">${esc(t('loading'))}</p></div>
    <section class="fair-absent"></section>
    <p class="hint">${esc(t('fair.ticksNote'))}</p>
    <p class="hint">${esc(t('weight.note'))}</p>`;

  loadFair().then((loaded) => {
    if (root !== view) return;
    map = loaded;
    view.querySelector('.fair-intro').textContent = t('fair.intro', map.event?.[lang] || map.event?.ar || '', formatDate(map.plan));
    draw();
  }).catch((error) => {
    console.error(error);
    if (root === view) view.querySelector('.fair-body').innerHTML = `<p class="status error">${esc(t('loadError'))}</p>`;
  });

  watchBagFields(view, drawWeight);
  view.querySelector('#fair-q').addEventListener('input', (e) => {
    query = e.target.value;
    draw();
  });
  view.addEventListener('change', (e) => {
    const box = e.target.closest('input[type=checkbox][data-id]');
    if (!box) return;
    if (box.checked) ticks.add(box.dataset.id);
    else ticks.delete(box.dataset.id);
    saveTicks();
    const scroll = window.scrollY;
    draw();
    window.scrollTo(0, scroll);
  });
  view.addEventListener('click', (e) => {
    const toggle = e.target.closest('.pri-toggle');
    if (toggle) {
      const p = toggle.dataset.pri;
      if (shown.has(p) && shown.size === 1) return; // keep at least one priority
      if (shown.has(p)) shown.delete(p);
      else shown.add(p);
      saveShown();
      draw();
      return;
    }
    const pin = e.target.closest('.fair-pin');
    if (pin) return focusStop(pin.dataset.n, true);
    const zoom = e.target.closest('.fair-zoom');
    if (zoom) {
      const on = view.querySelector('.fair-scroller').classList.toggle('zoomed');
      zoom.setAttribute('aria-pressed', String(on));
      zoom.textContent = t(on ? 'fair.zoomOut' : 'fair.zoomIn');
      return;
    }
    const go = e.target.closest('[data-go]');
    if (go) {
      query = '';
      view.querySelector('#fair-q').value = '';
      pending = go.dataset.go;
      if (location.hash === go.getAttribute('href')) {
        e.preventDefault();
        draw();
      }
      return;
    }
    const card = e.target.closest('.fair-stop');
    if (card && !e.target.closest('label')) focusStop(card.dataset.n, false);
  });
  view.addEventListener('keydown', (e) => {
    const pin = e.target.closest('.fair-pin');
    if (pin && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      focusStop(pin.dataset.n, true);
    }
  });
  return () => {
    root = null;
  };
}

// Another hall, from the tabs or the address bar: redraw without rebuilding the page.
export function update(param) {
  hall = Number(param) || hall;
  query = '';
  const input = root?.querySelector('#fair-q');
  if (input) input.value = '';
  draw();
}
