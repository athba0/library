// Shelf scan (#/isbn, #/isbn/3-5): Nasser asked (20 Dec 2026) to scan the ISBNs of
// the books he owns, shelf by shelf. Pick a shelf; its books are queued in shelf
// order, the camera stays open, and each barcode read goes to the book shown, then
// the next book comes up. «تخطَّ» marks a book with no barcode. At the end of a shelf
// the queue can go on to the next one.
//
// The scans stay in this browser (localStorage) until they are sent: copied, shared
// or saved as a file. scripts/isbn_scans.py then checks them against the store and
// the other ISBN sources before they go into the Sheet's ISBN column (J). Nothing is
// sent anywhere by the page itself.

import { CABINETS, data } from '../data.js';
import { fmt, t } from '../i18n.js';
import { toIsbn13 } from '../isbn.js';
import { normalize } from '../normalize.js';
import { canScan, openScanner } from '../scan.js';
import { esc, shelfLabel } from '../ui.js';

const STORE_KEY = 'library.isbnScans';
const ONLY_MISSING_KEY = 'library.isbnOnlyMissing';
const FORMAT = 'library-isbn-scans 1';
const SHELVES = ['1', '2', '3', '4', '5', '6', '7'];

let view = null;
let shelf = '';
let session = null; // the open camera queue, if any

export const title = () => t('isbn.title');

// --- What has been scanned ------------------------------------------------------

// { [book id]: { isbn: '978…' or '' (no barcode), at, shelf, pos, title, author } }
function loadScans() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
    return saved && typeof saved === 'object' ? saved : {};
  } catch {
    return {};
  }
}
let scans = loadScans();
const saveScans = () => localStorage.setItem(STORE_KEY, JSON.stringify(scans));
const onlyMissing = () => localStorage.getItem(ONLY_MISSING_KEY) === '1';

function shelves() {
  const map = new Map();
  for (const b of data.books) {
    if (!b.shelf || b.shelf === 'unconfirmed') continue;
    if (!map.has(b.shelf)) map.set(b.shelf, []);
    map.get(b.shelf).push(b);
  }
  return map;
}

// Shelves in walking order: cabinets as numbered, top shelf first, then the desk.
function shelfOrder(map) {
  const codes = CABINETS.flatMap((c) => SHELVES.map((s) => `${c}-${s}`));
  return [...codes, 'desk'].filter((code) => map.has(code));
}

const onFile = (book) => toIsbn13(book.isbn);

// new: no ISBN on file; same: the one on file; differs: another one; none: no barcode.
function statusOf(book, scan) {
  if (!scan) return '';
  if (!scan.isbn) return 'none';
  const known = onFile(book);
  if (!known) return 'new';
  return known === scan.isbn ? 'same' : 'differs';
}

// The books each scanned ISBN was given to, to warn when one number went to two
// different titles (a book scanned twice, or the queue out of step with the shelf).
function sharedIsbns() {
  const titles = new Map();
  for (const scan of Object.values(scans)) {
    if (!scan.isbn) continue;
    if (!titles.has(scan.isbn)) titles.set(scan.isbn, new Set());
    titles.get(scan.isbn).add(normalize(scan.title).replace(/\s+/g, ' ').trim());
  }
  return new Set([...titles].filter(([, set]) => set.size > 1).map(([isbn]) => isbn));
}

let byIsbn = null;
function booksOnFile(isbn) {
  if (!byIsbn) {
    byIsbn = new Map();
    for (const b of data.books) {
      const key = onFile(b);
      if (key) byIsbn.set(key, [...(byIsbn.get(key) || []), b]);
    }
  }
  return byIsbn.get(isbn) || [];
}

function record(book, isbn, map) {
  const list = map.get(book.shelf) || [];
  scans[book.id] = {
    isbn,
    at: new Date().toISOString(),
    shelf: book.shelf,
    pos: list.indexOf(book) + 1,
    title: book.title,
    author: book.author || '',
  };
  saveScans();
}

// --- Sending -------------------------------------------------------------------------

function exportText() {
  const order = new Map(data.books.map((b, i) => [b.id, i]));
  const rows = Object.entries(scans).sort(([a], [b]) => (order.get(a) ?? 1e9) - (order.get(b) ?? 1e9));
  const clean = (text) => String(text ?? '').replace(/[\t\r\n]+/g, ' ').trim();
  const byId = new Map(data.books.map((b) => [b.id, b]));
  const lines = rows.map(([id, s]) => {
    const book = byId.get(id);
    const status = book ? statusOf(book, s) : s.isbn ? 'unknown' : 'none';
    return [id, s.shelf, s.pos, s.isbn, status, clean(s.title), clean(s.author)].join('\t');
  });
  const today = new Date().toISOString().slice(0, 10);
  return [`${FORMAT} · ${today} · ${rows.length}`, 'id\tshelf\tpos\tisbn\tstatus\ttitle\tauthor', ...lines].join('\n') + '\n';
}

function counts() {
  const c = { all: 0, new: 0, differs: 0, same: 0, none: 0 };
  const byId = new Map(data.books.map((b) => [b.id, b]));
  for (const [id, scan] of Object.entries(scans)) {
    const book = byId.get(id);
    const status = book ? statusOf(book, scan) : scan.isbn ? 'new' : 'none';
    c.all++;
    c[status]++;
  }
  return c;
}

function sendSection() {
  const c = counts();
  if (!c.all) return '';
  const share = navigator.share ? `<button type="button" class="pick-button" data-send="share">${esc(t('isbn.share'))}</button>` : '';
  return `<section class="isbn-send">
    <h2>${esc(t('isbn.sendTitle'))}</h2>
    <p>${esc(t('isbn.counts', c))}</p>
    <p class="hint">${esc(t('isbn.sendHint'))}</p>
    <div class="isbn-send-buttons">
      ${share}
      <button type="button" class="pick-button" data-send="copy">${esc(t('isbn.copy'))}</button>
      <button type="button" class="pick-button" data-send="file">${esc(t('isbn.file'))}</button>
    </div>
    <p class="isbn-sent" role="status"></p>
    <button type="button" class="link-button" data-send="clear">${esc(t('isbn.clear'))}</button>
  </section>`;
}

async function send(kind, status) {
  const text = exportText();
  const name = `isbn-scans-${new Date().toISOString().slice(0, 10)}.tsv`;
  try {
    if (kind === 'copy') {
      await navigator.clipboard.writeText(text);
      status.textContent = t('isbn.copied');
    } else if (kind === 'share') {
      const file = new File([text], name, { type: 'text/tab-separated-values' });
      if (navigator.canShare?.({ files: [file] })) await navigator.share({ files: [file], title: t('isbn.title') });
      else await navigator.share({ title: t('isbn.title'), text });
    } else if (kind === 'file') {
      const link = document.createElement('a');
      link.href = URL.createObjectURL(new Blob([text], { type: 'text/tab-separated-values' }));
      link.download = name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }
  } catch (error) {
    if (error?.name !== 'AbortError') status.textContent = t('isbn.sendFailed');
  }
}

// --- Drawing -------------------------------------------------------------------------

function overview(map) {
  const cabinets = CABINETS.map((cabinet) => {
    const cells = SHELVES.map((s) => {
      const code = `${cabinet}-${s}`;
      const books = map.get(code) || [];
      const done = books.filter((b) => scans[b.id]).length;
      const state = !books.length ? 'empty' : done === books.length ? 'done' : done ? 'part' : '';
      return books.length
        ? `<a class="shelf-cell isbn-cell ${state}" href="#/isbn/${code}"
             aria-label="${esc(t('isbn.cell', cabinet, s, done, books.length))}">
             <span class="shelf-no" aria-hidden="true">${s}</span>
             <span class="shelf-count" aria-hidden="true">${fmt(done)}/${fmt(books.length)}</span></a>`
        : `<span class="shelf-cell isbn-cell empty" aria-hidden="true"><span class="shelf-no">${s}</span></span>`;
    }).join('');
    return `<section class="cabinet"><h2>${esc(t('cabinet', cabinet))}</h2><div class="shelf-stack">${cells}</div></section>`;
  }).join('');
  const desk = map.get('desk') || [];
  const deskDone = desk.filter((b) => scans[b.id]).length;
  const total = [...map.values()].reduce((n, list) => n + list.length, 0);
  const done = [...map.values()].reduce((n, list) => n + list.filter((b) => scans[b.id]).length, 0);
  return `
    <h1>${esc(t('isbn.title'))}</h1>
    <p>${esc(t('isbn.intro'))}</p>
    ${canScan() ? '' : `<p class="verdict maybe">${esc(t('isbn.noCamera'))}</p>`}
    <p class="count">${esc(t('isbn.progress', done, total))}</p>
    <div class="cabinets">${cabinets}</div>
    ${desk.length ? `<a class="shelf-cell desk-cell isbn-cell" href="#/isbn/desk">${esc(t('desk'))}
       <span class="muted">${fmt(deskDone)}/${fmt(desk.length)}</span></a>` : ''}
    ${sendSection()}`;
}

function shelfPage(map) {
  const books = map.get(shelf) || [];
  const order = shelfOrder(map);
  const at = order.indexOf(shelf);
  const prev = order[at - 1];
  const next = order[at + 1];
  const shared = sharedIsbns();
  const missingOnly = onlyMissing();
  const done = books.filter((b) => scans[b.id]).length;
  const items = books.map((b, i) => {
    const scan = scans[b.id];
    const status = statusOf(b, scan);
    const known = onFile(b);
    const lines = [];
    if (known) lines.push(`<span class="isbn-known">${esc(t('isbn.onFile'))} <bdi>${esc(b.isbn)}</bdi></span>`);
    if (scan?.isbn && status !== 'same') lines.push(`<span>${esc(t('isbn.scanned'))} <bdi>${esc(scan.isbn)}</bdi></span>`);
    const chips = status ? `<span class="chip isbn-${status}">${esc(t(`isbn.status.${status}`))}</span>` : '';
    const warn = scan?.isbn && shared.has(scan.isbn) ? `<span class="chip isbn-differs">${esc(t('isbn.shared'))}</span>` : '';
    const dim = missingOnly && known && !scan ? ' dim' : '';
    return `<li class="isbn-book${scan ? ' scanned' : ''}${dim}" data-id="${esc(b.id)}">
      <span class="isbn-pos" aria-hidden="true">${i + 1}</span>
      <span class="isbn-text">
        <span class="book-title" dir="auto">${esc(b.title)}${b.vol ? ` <span class="muted">(${esc(t('vol', b.vol))})</span>` : ''}</span>
        ${b.author ? `<span class="book-by" dir="auto">${esc(b.author)}</span>` : ''}
        ${lines.length ? `<span class="book-meta">${lines.join(' · ')}</span>` : ''}
        ${chips || warn ? `<span class="book-tags">${chips}${warn}</span>` : ''}
      </span>
      <span class="isbn-actions">
        ${canScan() ? `<button type="button" class="link-button" data-from="${i}">${esc(t('isbn.fromHere'))}</button>` : ''}
        ${scan ? `<button type="button" class="link-button" data-undo="${esc(b.id)}">${esc(t('isbn.undo'))}</button>` : ''}
      </span>
    </li>`;
  }).join('');
  return `
    <p><a href="#/isbn">${esc(t('isbn.allShelves'))}</a></p>
    <h1>${esc(shelfLabel(shelf))}</h1>
    <p class="count">${esc(t('isbn.shelfCount', books.length, done))}</p>
    <label class="toggle"><input type="checkbox" class="only-missing" ${missingOnly ? 'checked' : ''}>
      <span>${esc(t('isbn.onlyMissing'))}</span></label>
    ${canScan()
      ? `<p><button type="button" class="pick-button isbn-start">${esc(t(done ? 'isbn.continue' : 'isbn.start'))}</button></p>`
      : `<p class="verdict maybe">${esc(t('isbn.noCamera'))}</p>`}
    <ol class="isbn-list">${items}</ol>
    <nav class="isbn-shelves" aria-label="${esc(t('isbn.otherShelves'))}">
      ${prev ? `<a href="#/isbn/${prev}">→ ${esc(shelfLabel(prev))}</a>` : '<span></span>'}
      ${next ? `<a href="#/isbn/${next}">${esc(shelfLabel(next))} ←</a>` : '<span></span>'}
    </nav>
    ${sendSection()}`;
}

function draw() {
  if (!view) return;
  const map = shelves();
  view.innerHTML = shelf && map.has(shelf) ? shelfPage(map) : overview(map);
}

// --- The queue ---------------------------------------------------------------------

// Opens the camera on this shelf's books, skipping those already scanned (and, with
// «only missing», those with an ISBN on file). `from` starts at that book whatever
// its state («امسح من هنا», to scan a book again); without it, at the first one wanted.
function startQueue(from, opener) {
  const map = shelves();
  const wanted = (b) => !scans[b.id] && !(onlyMissing() && onFile(b));
  let books = map.get(shelf) || [];
  let at = from ?? books.findIndex(wanted);
  let lastSaid = '';

  const step = () => {
    if (at < 0 || at >= books.length) {
      const order = shelfOrder(map);
      const next = order.slice(order.indexOf(shelf) + 1).find((code) => (map.get(code) || []).some(wanted));
      session.caption(t('isbn.shelfDone', shelfLabel(shelf)), next ? t('isbn.nextShelf', shelfLabel(next)) : t('isbn.allDone'), '');
      session.say(lastSaid);
      session.controls(next
        ? [{ label: t('isbn.goNext'), main: true, onClick: () => goTo(next) }, { label: t('scan.close'), onClick: () => session.close() }]
        : [{ label: t('scan.close'), main: true, onClick: () => session.close() }]);
      return;
    }
    const b = books[at];
    session.caption(t('isbn.step', shelfLabel(shelf), at + 1, books.length), b.title + (b.vol ? ` (${t('vol', b.vol)})` : ''), b.author || '');
    session.controls([
      { label: t('isbn.back'), onClick: back },
      { label: t('isbn.skip'), main: true, onClick: skip },
    ]);
  };
  const advance = () => {
    const next = books.findIndex((b, i) => i > at && wanted(b));
    at = next < 0 ? books.length : next;
    draw();
    step();
  };
  const skip = () => {
    if (at >= 0 && at < books.length) {
      record(books[at], '', map);
      lastSaid = t('isbn.saidSkip', books[at].title);
      session.say(lastSaid);
    }
    advance();
  };
  // Back to the book before, scanned or not, to scan it again.
  const back = () => {
    at = Math.max(0, Math.min(at, books.length) - 1);
    session.say('');
    step();
  };
  const goTo = (code) => {
    shelf = code;
    history.replaceState(null, '', `#/isbn/${code}`);
    books = map.get(code) || [];
    at = books.findIndex(wanted);
    lastSaid = '';
    draw();
    session.say(t('scan.hint'));
    step();
  };

  const onCode = (isbn) => {
    if (at < 0 || at >= books.length) return '';
    const current = books[at];
    const owners = booksOnFile(isbn).filter((b) => b.id !== current.id);
    // The number on file for another book: that book is in hand, not this one.
    if (owners.length && onFile(current) !== isbn) {
      const owner = owners.find((b) => b.shelf === shelf) || owners[0];
      record(owner, isbn, map);
      draw();
      return t('isbn.saidOther', owner.title, shelfLabel(owner.shelf));
    }
    record(current, isbn, map);
    lastSaid = t(`isbn.said.${statusOf(current, scans[current.id])}`, current.title);
    advance();
    return lastSaid;
  };

  session = openScanner(onCode, { opener, queue: true, onClose: () => { session = null; draw(); } });
  step();
}

// --- The page ------------------------------------------------------------------------

export function render(root, param) {
  view = root;
  scans = loadScans();
  shelf = param || '';
  draw();
  const onClick = (event) => {
    const target = event.target.closest('button');
    if (!target) return;
    if (target.classList.contains('isbn-start')) startQueue(null, target);
    else if (target.dataset.from) startQueue(Number(target.dataset.from), target);
    else if (target.dataset.undo) {
      delete scans[target.dataset.undo];
      saveScans();
      draw();
    } else if (target.dataset.send === 'clear') {
      if (confirm(t('isbn.clearConfirm', Object.keys(scans).length))) {
        scans = {};
        saveScans();
        draw();
      }
    } else if (target.dataset.send) {
      send(target.dataset.send, view.querySelector('.isbn-sent'));
    }
  };
  const onChange = (event) => {
    if (!event.target.classList.contains('only-missing')) return;
    localStorage.setItem(ONLY_MISSING_KEY, event.target.checked ? '1' : '0');
    draw();
  };
  root.addEventListener('click', onClick);
  root.addEventListener('change', onChange);
  return () => {
    session?.close();
    root.removeEventListener('click', onClick);
    root.removeEventListener('change', onChange);
    view = null;
  };
}

export function update(param) {
  if ((param || '') === shelf) return;
  session?.close();
  shelf = param || '';
  draw();
  window.scrollTo(0, 0);
}
