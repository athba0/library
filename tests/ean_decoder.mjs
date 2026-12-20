// Checks the barcode reader (site/js/ean.js) on barcodes drawn here: at several sizes,
// blurred, noisy, lit unevenly, at a slant and upside down. It must read the easy
// ones every time, most of the hard ones, and never return a wrong number.
// Run: node tests/ean_decoder.mjs   (it also runs in a browser, for checking by hand)
import { readRow, readRows } from '../site/js/ean.js';
import { readIsbnQuery, toIsbn13, validEan13 } from '../site/js/isbn.js';

const L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011'];
const R = L.map((bits) => [...bits].map((b) => (b === '1' ? '0' : '1')).join(''));
const G = R.map((bits) => [...bits].reverse().join(''));
const FIRST = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'];

function withCheckDigit(body) {
  let sum = 0;
  for (let i = 0; i < 12; i++) sum += Number(body[i]) * (i % 2 ? 3 : 1);
  return body + ((10 - (sum % 10)) % 10);
}

function modules(code) {
  let bits = '101';
  for (let i = 1; i <= 6; i++) bits += (FIRST[code[0]][i - 1] === 'L' ? L : G)[code[i]];
  bits += '01010';
  for (let i = 7; i <= 12; i++) bits += R[code[i]];
  return bits + '101';
}

// A small deterministic random number generator (mulberry32), so failures repeat.
function random(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// One camera row across the barcode: `scale` pixels per module, growing by `slant`
// (a fraction) from one end to the other, with a quiet zone, blur, noise and light
// falling off across the row.
function draw(code, { scale, slant = 0, blur = 0, noise = 0, unevenLight = false, flip = false, seed = 1 }) {
  let bits = modules(code);
  if (flip) bits = [...bits].reverse().join('');
  const quiet = 12 * scale;
  const span = 95 * scale * (1 + slant / 2);
  const width = Math.ceil(quiet * 2 + span);
  const moduleAt = (x) => {
    // Position along the code, with the module width growing linearly (a slant).
    const u = (x - quiet) / scale;
    const m = slant ? (Math.sqrt(1 + (2 * slant * u) / 95) - 1) / (slant / 95) : u;
    return Math.floor(m);
  };
  const row = new Float32Array(width);
  for (let x = 0; x < width; x++) {
    let dark = 0;
    for (let k = 0; k < 8; k++) {
      const m = moduleAt(x + (k + 0.5) / 8);
      if (m >= 0 && m < 95 && bits[m] === '1') dark++;
    }
    row[x] = 225 - (dark / 8) * 190;
  }
  let out = row;
  if (blur) {
    const radius = Math.ceil(blur * 3);
    const kernel = [];
    for (let i = -radius; i <= radius; i++) kernel.push(Math.exp(-(i * i) / (2 * blur * blur)));
    const total = kernel.reduce((a, b) => a + b, 0);
    out = new Float32Array(width);
    for (let x = 0; x < width; x++) {
      let v = 0;
      for (let i = -radius; i <= radius; i++) v += row[Math.min(width - 1, Math.max(0, x + i))] * kernel[i + radius];
      out[x] = v / total;
    }
  }
  const rand = random(seed);
  const result = new Uint8ClampedArray(width);
  for (let x = 0; x < width; x++) {
    const light = unevenLight ? 0.55 + 0.45 * (x / width) : 1;
    const grain = noise ? (rand() + rand() + rand() - 1.5) * 2 * noise : 0;
    result[x] = out[x] * light + grain;
  }
  return result;
}

const codes = ['978977093301', '978995389346', '978614025055', '978184749116', '979102345678', '978603000110']
  .map(withCheckDigit);
let failures = 0;
const fail = (message) => {
  if (failures < 15) console.error(message);
  failures++;
};

// A phone camera gives about 4–10 pixels per module when the barcode fills the guide.
// Easy: at least 3 pixels per module, a little blur and noise. Every one must read.
// Sharp: at least 4.7 pixels per module, whatever the blur, noise, light or slant.
// Hard: everything, down to 1.6 pixels per module and heavy blur. Most must read.
let easy = 0;
let easyRead = 0;
let sharp = 0;
let sharpRead = 0;
let hard = 0;
let hardRead = 0;
let seed = 1;
for (const code of codes) {
  for (const scale of [1.6, 2.2, 3.1, 4.7, 7.3]) {
    for (const blur of [0, 0.7, 1.4]) {
      for (const noise of [0, 6, 14]) {
        for (const unevenLight of [false, true]) {
          for (const flip of [false, true]) {
            for (const slant of [0, 0.25]) {
              const options = { scale, blur, noise, unevenLight, flip, slant, seed: seed++ };
              const read = readRow(draw(code, options));
              for (const r of read) if (r !== code) fail(`Wrong number ${r} for ${code} ${JSON.stringify(options)}`);
              hard++;
              if (read.length) hardRead++;
              if (scale >= 4.7) {
                sharp++;
                if (read.length) sharpRead++;
              }
              if (scale >= 3.1 && blur <= 0.7 && noise <= 6) {
                easy++;
                if (read.length) easyRead++;
                else fail(`Not read: ${code} ${JSON.stringify(options)}`);
              }
            }
          }
        }
      }
    }
  }
}
if (sharpRead / sharp < 0.98) fail(`Only ${sharpRead} of ${sharp} sharp barcodes read.`);
if (hardRead / hard < 0.7) fail(`Only ${hardRead} of ${hard} barcodes read in all.`);

// Several rows of one frame vote; noise alone never makes a number.
const rand = random(99);
const noiseRows = Array.from({ length: 200 }, () => Uint8ClampedArray.from({ length: 900 }, () => rand() * 255));
const fromNoise = readRows(noiseRows);
if (fromNoise) fail(`Read ${fromNoise.code} from noise.`);
const frame = readRows([draw(codes[0], { scale: 3, seed: 5 }), draw(codes[0], { scale: 3, seed: 6, noise: 8 }), noiseRows[0]]);
if (!frame || frame.code !== codes[0] || frame.votes !== 2) fail(`Frame vote: ${JSON.stringify(frame)}`);

// One damaged digit: no number, rather than a wrong one.
const damaged = draw(codes[1], { scale: 3 });
for (let x = 120; x < 128; x++) damaged[x] = 225;
for (const r of readRow(damaged)) if (r !== codes[1]) fail(`Wrong number ${r} from a damaged barcode`);

// The ISBN helpers.
const checks = [
  [validEan13('9789953893464'), true],
  [validEan13('9789953893465'), false],
  [toIsbn13('0-14-044913-2'), '9780140449136'],
  [toIsbn13('080442957X'), '9780804429573'],
  [toIsbn13('0140449130'), ''], // wrong check digit
  [toIsbn13('9780140449136'), '9780140449136'],
  [toIsbn13('6281234567890'), ''], // a shop barcode, not an ISBN
  [JSON.stringify(readIsbnQuery('978-0-14-044913-6')), '{"isbn":"9780140449136"}'],
  [JSON.stringify(readIsbnQuery('1984')), 'null'],
  [JSON.stringify(readIsbnQuery('97801404491')), '{"partial":true}'],
  [JSON.stringify(readIsbnQuery('9780140449137')), '{"bad":true}'],
];
for (const [got, want] of checks) if (got !== want) fail(`ISBN helper: got ${got}, want ${want}`);

const summary =
  `ean.js read ${easyRead}/${easy} easy, ${sharpRead}/${sharp} sharp and ${hardRead}/${hard} barcodes in all, ` +
  'with no wrong numbers.';
if (failures) {
  console.error(`${failures} failures. ${summary}`);
  globalThis.process?.exit(1);
} else {
  console.log(summary);
}
export { failures, summary, draw, codes };
