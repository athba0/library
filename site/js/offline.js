// Offline: registers the service worker (sw.js), which keeps a copy of the site on
// the phone, says in the footer whether the site will open offline, and offers a
// reload when a newer version has been saved in the background.

import { t } from './i18n.js';
import { esc } from './ui.js';

const state = { ready: false, online: navigator.onLine };
let onChange = () => {};

// The footer's note, or '' while the copy is not saved yet (or on a local preview,
// where sw.js keeps nothing).
export function offlineNote() {
  if (!state.online) return t('offline.now');
  return state.ready ? t('offline.ready') : '';
}

// Asks the worker that answers this page which version it is ('dev' keeps nothing).
function workerVersion() {
  const worker = navigator.serviceWorker.controller;
  if (!worker) return Promise.resolve(null);
  return new Promise((resolve) => {
    const channel = new MessageChannel();
    channel.port1.onmessage = (event) => resolve(event.data);
    worker.postMessage('version', [channel.port2]);
    setTimeout(() => resolve(null), 2000);
  });
}

async function refresh() {
  state.online = navigator.onLine;
  const version = await workerVersion();
  state.ready = !!version && version !== 'dev';
  onChange();
}

function offerReload() {
  if (document.querySelector('.update-bar')) return;
  const bar = document.createElement('div');
  bar.className = 'update-bar';
  bar.setAttribute('role', 'status');
  bar.innerHTML = `<p>${esc(t('offline.update'))}</p><button type="button">${esc(t('offline.reload'))}</button>`;
  bar.querySelector('button').addEventListener('click', () => location.reload());
  document.body.append(bar);
}

// `changed` is called whenever offlineNote() may read differently.
export function startOffline(changed) {
  onChange = changed;
  window.addEventListener('online', refresh);
  window.addEventListener('offline', refresh);
  if (!('serviceWorker' in navigator)) return;

  // A page already answered by a worker that gets a new one has just been updated;
  // a page that had none (the first visit) has just been saved for offline use.
  let hadWorker = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (hadWorker) offerReload();
    hadWorker = true;
    refresh();
  });

  navigator.serviceWorker
    .register('sw.js')
    .then((registration) => {
      // Look for a newer version whenever the visitor comes back to the tab.
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible' && navigator.onLine) registration.update().catch(() => {});
      });
    })
    .catch((error) => console.warn('Offline copy not available:', error));
  refresh();
}
