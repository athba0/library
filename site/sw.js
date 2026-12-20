// Service worker: keeps a copy of the whole site on the visitor's phone, so it opens
// with no connection (made for the book fair, where the signal is weak). See
// docs/SITE_SPEC.md, "Offline".
//
// VERSION and FILES are filled in by scripts/stamp_sw.py when the site is deployed
// (.github/workflows/pages.yml). VERSION is a hash of those files, so any change
// to the site makes a new service worker: it downloads the new files in the
// background, swaps them in all at once, and the page offers a reload. Unstamped (a
// local preview) it keeps nothing, so a preview always shows the files on disk.
//
// Kept: every file of the site (FILES) and, as they are seen, the covers in covers/
// and the web font. Not kept: covers from other sites (Open Library, Neel wa Furat),
// which the page replaces with drawn ones when they do not load.

const VERSION = 'dev';
const FILES = [];

const PREFIX = 'library-';
const SITE = `${PREFIX}site-${VERSION}`;
const EXTRA = `${PREFIX}extra`;
const EXTRA_LIMIT = 400;
const FONT_HOSTS = ['https://fonts.googleapis.com', 'https://fonts.gstatic.com'];
const BASE = new URL('./', self.location).pathname; // e.g. /library/

self.addEventListener('install', (event) => {
  if (!FILES.length) {
    self.skipWaiting();
    return;
  }
  event.waitUntil(
    (async () => {
      const cache = await caches.open(SITE);
      try {
        await Promise.all(
          FILES.map(async (file) => {
            // The query string makes GitHub's CDN send the new file, not a copy it kept.
            const response = await fetch(`${file}?v=${VERSION}`, { cache: 'no-store' });
            if (!response.ok) throw new Error(`${file}: HTTP ${response.status}`);
            await cache.put(file, response);
          }),
        );
      } catch (error) {
        await caches.delete(SITE); // all or nothing: the old copy stays in use
        throw error;
      }
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith(PREFIX) && name !== SITE && name !== EXTRA) await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

// The page asks which version answers it; 'dev' means nothing is kept.
self.addEventListener('message', (event) => {
  if (event.data === 'version') event.ports[0]?.postMessage(FILES.length ? VERSION : 'dev');
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET' || !FILES.length) return;
  const url = new URL(request.url);
  if (url.origin === self.location.origin && url.pathname.startsWith(BASE)) {
    let path = url.pathname.slice(BASE.length);
    if (request.mode === 'navigate' && (path === '' || path === 'index.html')) path = 'index.html';
    if (FILES.includes(path)) event.respondWith(fromSite(path, request));
    else if (path.startsWith('covers/')) event.respondWith(fromExtra(request));
  } else if (FONT_HOSTS.includes(url.origin)) {
    event.respondWith(fromExtra(request));
  }
});

// The kept copy first, so the site opens at once and offline; the network only if
// the copy is missing.
async function fromSite(path, request) {
  const cached = await caches.match(path, { cacheName: SITE });
  return cached || fetch(request);
}

async function fromExtra(request) {
  const cache = await caches.open(EXTRA);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) {
    await cache.put(request, response.clone());
    const keys = await cache.keys();
    for (const key of keys.slice(0, Math.max(0, keys.length - EXTRA_LIMIT))) await cache.delete(key);
  }
  return response;
}
