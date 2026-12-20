// The camera: reads the barcode on the back of a book. «هل عندي؟» hands one ISBN to
// its search box; the shelf scan (views/isbn.js) keeps the camera open and reads a
// queue of books one after another. It uses the browser's own BarcodeDetector where there is
// one (Chrome on Android) and ean.js elsewhere (Safari on the iPhone). Frames are
// read in the page and never kept or sent anywhere.

import { readRows } from './ean.js';
import { t } from './i18n.js';
import { esc } from './ui.js';

const BAND_TOP = 0.32; // the guide box: the middle 36% of the frame's height,
const BAND_HEIGHT = 0.36; // which the CSS draws at the same place (.scanner-guide)
const ROWS = 15; // rows of each frame read by ean.js
const AGREE_MS = 1500; // two frames that agree within this time confirm a code
const REPEAT_MS = 2000; // in a queue, a code is taken again only after this long out of sight

// Cameras need a secure page (https or localhost) and a browser that offers them.
export const canScan = () => window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;

// Opens the camera full screen and calls onCode(isbn) for an ISBN it reads.
//   opener: where the focus goes back on closing (the scan button, not a search box,
//     whose focus would bring up the keyboard).
//   queue: keep the camera open after a read. onCode may return a message to show.
//     The same ISBN is not taken again until it has been out of sight a moment, so
//     a book held up a little long is read once.
//   onClose: called once the camera has closed, however it closed.
// Returns { close, caption(step, title, author), controls([{label, onClick}]), say(text) }.
export function openScanner(onCode, { opener = document.activeElement, queue = false, onClose } = {}) {
  const box = document.createElement('div');
  box.className = queue ? 'scanner queue' : 'scanner';
  box.setAttribute('role', 'dialog');
  box.setAttribute('aria-modal', 'true');
  box.setAttribute('aria-labelledby', 'scanner-title');
  box.innerHTML = `
    <div class="scanner-bar">
      <h2 id="scanner-title">${esc(t('scan.title'))}</h2>
      <button type="button" class="scanner-close">${esc(t('scan.close'))}</button>
    </div>
    <div class="scanner-caption" hidden>
      <p class="scanner-step"></p>
      <p class="scanner-book" dir="auto"></p>
      <p class="scanner-by" dir="auto"></p>
    </div>
    <div class="scanner-stage">
      <div class="scanner-view">
        <video muted playsinline autoplay></video>
        <div class="scanner-guide" aria-hidden="true"></div>
      </div>
    </div>
    <p class="scanner-msg" role="status">${esc(t('scan.starting'))}</p>
    <div class="scanner-tools"></div>`;
  document.body.append(box);
  document.documentElement.classList.add('scanning');

  const video = box.querySelector('video');
  const view = box.querySelector('.scanner-view');
  const message = box.querySelector('.scanner-msg');
  const closeButton = box.querySelector('.scanner-close');
  const captionBox = box.querySelector('.scanner-caption');
  const tools = box.querySelector('.scanner-tools');
  closeButton.focus();

  const canvas = document.createElement('canvas');
  const context = canvas.getContext('2d', { willReadFrequently: true });
  let stream = null;
  let detector = null;
  let timer = 0;
  let closed = false;
  let last = { code: '', at: 0 };
  let taken = { code: '', at: 0 }; // the last code accepted, and when it was last seen

  function close() {
    if (closed) return;
    closed = true;
    clearTimeout(timer);
    stream?.getTracks().forEach((track) => track.stop());
    box.remove();
    document.documentElement.classList.remove('scanning');
    document.removeEventListener('keydown', onKey, true);
    document.removeEventListener('visibilitychange', onHide);
    if (opener?.isConnected) opener.focus();
    onClose?.();
  }

  function onKey(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      close();
    } else if (event.key === 'Tab') {
      // Keep the focus inside: cycle through this screen's buttons.
      event.preventDefault();
      const buttons = [...box.querySelectorAll('button:not([disabled])')];
      const at = buttons.indexOf(document.activeElement);
      buttons[(at + (event.shiftKey ? -1 : 1) + buttons.length) % buttons.length]?.focus();
    }
  }
  // A phone pauses the camera when the page is hidden; let it go rather than hold it.
  const onHide = () => document.hidden && close();
  document.addEventListener('keydown', onKey, true);
  document.addEventListener('visibilitychange', onHide);
  closeButton.addEventListener('click', close);

  function accept(code) {
    const now = performance.now();
    if (code === taken.code && now - taken.at < REPEAT_MS) {
      taken.at = now; // still in sight: the same book
      return;
    }
    if (!/^97[89]/.test(code)) {
      message.textContent = t('scan.notIsbn'); // a shop's own barcode; keep looking
      return;
    }
    taken = { code, at: now };
    navigator.vibrate?.(60);
    if (!queue) {
      close();
      onCode(code);
      return;
    }
    const said = onCode(code);
    if (said && !closed) message.textContent = said;
  }

  async function viaDetector() {
    try {
      const found = await detector.detect(video);
      return found.map((f) => f.rawValue).find((v) => /^\d{13}$/.test(v)) || '';
    } catch {
      detector = null; // fall back to ean.js
      return '';
    }
  }

  // ean.js reads rows across the guide box. A code counts when two rows of one
  // frame agree, or two frames in a row.
  function viaRows() {
    const width = video.videoWidth;
    const height = Math.round(video.videoHeight * BAND_HEIGHT);
    const top = Math.round(video.videoHeight * BAND_TOP);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    context.drawImage(video, 0, top, width, height, 0, 0, width, height);
    const rows = [];
    for (let k = 0; k < ROWS; k++) {
      const y = Math.min(height - 1, Math.round(((k + 0.5) / ROWS) * height));
      const pixels = context.getImageData(0, y, width, 1).data;
      const row = new Uint8ClampedArray(width);
      for (let x = 0; x < width; x++) {
        row[x] = (pixels[4 * x] * 77 + pixels[4 * x + 1] * 150 + pixels[4 * x + 2] * 29) >> 8;
      }
      rows.push(row);
    }
    const best = readRows(rows);
    if (!best) return '';
    const now = performance.now();
    const agreed = best.votes >= 2 || (best.code === last.code && now - last.at < AGREE_MS);
    last = { code: best.code, at: now };
    return agreed ? best.code : '';
  }

  async function tick() {
    if (closed) return;
    if (video.readyState >= 2 && video.videoWidth) {
      const code = detector ? await viaDetector() : viaRows();
      if (closed) return;
      if (code) accept(code);
    }
    if (!closed) timer = setTimeout(tick, detector ? 120 : 60);
  }

  async function start() {
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1920 }, height: { ideal: 1080 } },
      });
    } catch (error) {
      const denied = error?.name === 'NotAllowedError' || error?.name === 'SecurityError';
      message.textContent = t(denied ? 'scan.denied' : 'scan.noCamera');
      box.classList.add('failed');
      return;
    }
    if (closed) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    video.srcObject = stream;
    video.addEventListener('loadedmetadata', () => {
      // The box takes the frame's shape, so the guide sits exactly where rows are read.
      view.style.setProperty('--ratio', String(video.videoWidth / video.videoHeight));
    });
    try {
      await video.play();
    } catch {
      // autoplay and playsinline let it start; if not, frames still arrive
    }
    if ('BarcodeDetector' in window) {
      try {
        const formats = await window.BarcodeDetector.getSupportedFormats();
        if (formats.includes('ean_13')) detector = new window.BarcodeDetector({ formats: ['ean_13'] });
      } catch {
        detector = null;
      }
    }
    if (!closed) message.textContent = t('scan.hint');
    tick();
  }

  start();
  return {
    close,
    caption(step, title, author) {
      captionBox.hidden = !title;
      captionBox.querySelector('.scanner-step').textContent = step || '';
      captionBox.querySelector('.scanner-book').textContent = title || '';
      captionBox.querySelector('.scanner-by').textContent = author || '';
    },
    controls(list) {
      tools.replaceChildren(
        ...list.map(({ label, onClick, main }) => {
          const button = document.createElement('button');
          button.type = 'button';
          button.textContent = label;
          if (main) button.className = 'main';
          button.addEventListener('click', onClick);
          return button;
        }),
      );
    },
    say(text) {
      if (!closed) message.textContent = text;
    },
  };
}
