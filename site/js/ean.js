// Reads the EAN-13 barcode on the back of a book (it carries the ISBN) from rows of
// a camera frame. scan.js uses it where the browser has no BarcodeDetector, which
// is the case in Safari on the iPhone. Pure functions, so tests/ean_decoder.mjs
// can run it without a camera.
//
// An EAN-13 is 95 modules wide: a start guard (bar, space, bar), six digits of 7
// modules, a middle guard (5 one-module runs), six more digits and an end guard.
// Each digit is drawn as 4 runs. On the left half a digit is an L or a G code, and
// which digits are G tells the first digit; the right half uses R codes. L and R
// codes have the same run widths (R starts with a bar), and a G code's widths are
// the L code's in reverse.

import { validEan13 } from './isbn.js';

const L_RUNS = [
  [3, 2, 1, 1], [2, 2, 2, 1], [2, 1, 2, 2], [1, 4, 1, 1], [1, 1, 3, 2],
  [1, 2, 3, 1], [1, 1, 1, 4], [1, 3, 1, 2], [1, 2, 1, 3], [3, 1, 1, 2],
];
const G_RUNS = L_RUNS.map((runs) => [...runs].reverse());
const FIRST_DIGIT = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'];
const MAX_EDGE_ERROR = 0.8; // in modules, summed over the two measures below
const RUNS_PER_CODE = 59; // 3 + 6 × 4 + 5 + 6 × 4 + 3

// The digit drawn by 4 runs, measured in modules of that digit's own width (7
// modules), so a barcode seen at a slant still reads. Bars that print or photograph
// a little thick make every bar wider and every space narrower by the same amount,
// so the digit is told by the widths of bar-and-space pairs (edge to similar edge),
// where that cancels out. Two pairs of digits (1 and 7, 2 and 8) share those widths;
// the run widths themselves choose between them.
function readDigit(runs, at, withG) {
  const total = runs[at] + runs[at + 1] + runs[at + 2] + runs[at + 3];
  const unit = total / 7;
  const w = [runs[at] / unit, runs[at + 1] / unit, runs[at + 2] / unit, runs[at + 3] / unit];
  const e1 = w[0] + w[1];
  const e2 = w[1] + w[2];
  const found = [];
  for (const [table, kind] of withG ? [[L_RUNS, 'L'], [G_RUNS, 'G']] : [[L_RUNS, 'L']]) {
    for (let d = 0; d < 10; d++) {
      const p = table[d];
      const shape = (p[0] + p[1]) * 10 + p[1] + p[2];
      const edge = Math.abs(e1 - p[0] - p[1]) + Math.abs(e2 - p[1] - p[2]);
      const run = Math.abs(w[0] - p[0]) + Math.abs(w[1] - p[1]) + Math.abs(w[2] - p[2]) + Math.abs(w[3] - p[3]);
      found.push({ digit: d, kind, shape, edge, run });
    }
  }
  found.sort((a, b) => a.edge - b.edge || a.run - b.run);
  const best = found[0];
  const rival = found.find((f) => f.shape !== best.shape);
  if (best.edge > MAX_EDGE_ERROR || rival.edge - best.edge < 0.25) return null;
  return best;
}

// Runs of about one module each, compared with the module size around them.
function guardFits(runs, at, count, module) {
  for (let k = 0; k < count; k++) {
    const w = runs[at + k] / module;
    if (w < 0.4 || w > 1.9) return false;
  }
  return true;
}

// Reads a code whose start guard's first bar is runs[s]. `runs` alternate bar and
// space, so the caller only passes indexes of bars.
function decodeAt(runs, s) {
  if (s < 1 || s + RUNS_PER_CODE > runs.length) return null;
  const startModule = (runs[s] + runs[s + 1] + runs[s + 2]) / 3;
  if (!guardFits(runs, s, 3, startModule)) return null;
  if (runs[s - 1] < 3 * startModule) return null; // the quiet zone before the code

  const digits = [];
  let parity = '';
  for (let i = 0; i < 6; i++) {
    const found = readDigit(runs, s + 3 + i * 4, true);
    if (!found) return null;
    digits.push(found.digit);
    parity += found.kind;
  }
  const middle = s + 27;
  const middleModule = (runs[middle] + runs[middle + 1] + runs[middle + 2] + runs[middle + 3] + runs[middle + 4]) / 5;
  if (!guardFits(runs, middle, 5, middleModule)) return null;
  for (let i = 0; i < 6; i++) {
    const found = readDigit(runs, middle + 5 + i * 4, false);
    if (!found) return null;
    digits.push(found.digit);
  }
  const end = s + 56;
  const endModule = (runs[end] + runs[end + 1] + runs[end + 2]) / 3;
  if (!guardFits(runs, end, 3, endModule)) return null;
  if (end + 3 < runs.length && runs[end + 3] < 3 * endModule) return null; // quiet zone after

  // The two halves are 42 modules each; at a slant they differ, but not by much.
  // And the guards' runs are one module of the code as a whole.
  const left = runs.slice(s + 3, middle).reduce((a, b) => a + b, 0);
  const right = runs.slice(middle + 5, end).reduce((a, b) => a + b, 0);
  if (left / right < 0.7 || left / right > 1.43) return null;
  const module = (left + right) / 84;
  for (const m of [startModule, middleModule, endModule]) if (m < 0.5 * module || m > 1.7 * module) return null;

  const first = FIRST_DIGIT.indexOf(parity);
  if (first < 0) return null;
  const code = String(first) + digits.join('');
  return validEan13(code) ? code : null;
}

// Where a row of brightness values (0 dark – 255 light) crosses `threshold`, to a
// fraction of a pixel, turned into run widths. To flip from light to dark a pixel
// must fall `band` below the level, and to flip back rise `band` above it, so noise
// near an edge does not split it into slivers; both edges of a bar move the same
// way, so its width holds. Returns the widths and whether the first run is dark.
function runsOf(row, threshold, band = 0) {
  const edges = [0];
  let dark = row[0] < threshold(0);
  const firstDark = dark;
  for (let i = 1; i < row.length; i++) {
    const level = threshold(i) + (dark ? band : -band);
    if (dark ? row[i] > level : row[i] < level) {
      const a = row[i - 1];
      const b = row[i];
      edges.push(i - 1 + (a === b ? 0.5 : Math.min(1, Math.max(0, (level - a) / (b - a)))));
      dark = !dark;
    }
  }
  edges.push(row.length);
  const runs = [];
  for (let i = 1; i < edges.length; i++) runs.push(Math.max(edges[i] - edges[i - 1], 0.01));
  return { runs, firstDark };
}

function decodeRuns(runs, firstDark) {
  for (let s = firstDark ? 0 : 1; s + RUNS_PER_CODE <= runs.length; s += 2) {
    const code = decodeAt(runs, s);
    if (code) return code;
  }
  return null;
}

// Two ways to tell bars from spaces: one level for the whole row (halfway between
// its dark and light ends), and one that follows the light across the row (the
// mean of the pixels around each one), for a barcode lit unevenly.
function thresholds(row) {
  const sorted = Float32Array.from(row).sort();
  const dark = sorted[Math.floor(sorted.length * 0.05)];
  const light = sorted[Math.floor(sorted.length * 0.95)];
  if (light - dark < 24) return { levels: [], band: 0 }; // too flat to hold a barcode
  const middle = (dark + light) / 2;

  const half = Math.max(8, Math.round(row.length / 24));
  const sums = new Float64Array(row.length + 1);
  const squares = new Float64Array(row.length + 1);
  for (let i = 0; i < row.length; i++) {
    sums[i + 1] = sums[i] + row[i];
    squares[i + 1] = squares[i] + row[i] * row[i];
  }
  // On plain paper (the margin around the code) the local mean is the paper itself,
  // and shading or grain would turn into bars, so where the light hardly varies the
  // level drops well below it.
  const flat = (light - dark) * 0.1;
  const local = (i) => {
    const a = Math.max(0, i - half);
    const b = Math.min(row.length, i + half + 1);
    const mean = (sums[b] - sums[a]) / (b - a);
    const spread = Math.sqrt(Math.max(0, (squares[b] - squares[a]) / (b - a) - mean * mean));
    return spread < flat ? mean - (light - dark) * 0.3 : mean;
  };
  return { levels: [() => middle, local], band: (light - dark) * 0.06 };
}

// Every code read from one row of brightness values: forwards and backwards (the
// book may be upside down), with each way of thresholding, with and without the
// band, from the row as it is and lightly smoothed (smoothing quiets noise, but can
// close a narrow space on a small barcode). A wrong read is unlikely: it must fit
// the guards, the quiet zones and the check digit.
export function readRow(row) {
  const smooth = new Float32Array(row.length);
  for (let i = 0; i < row.length; i++) {
    smooth[i] = (row[Math.max(0, i - 1)] + 2 * row[i] + row[Math.min(row.length - 1, i + 1)]) / 4;
  }
  const codes = [];
  for (const values of [smooth, Float32Array.from(row)]) {
    const { levels, band } = thresholds(values);
    for (const threshold of levels) {
      // With the band for noisy rows, without it for small blurred codes, whose
      // narrow spaces are too faint to clear it.
      for (const b of [band, 0]) {
        const { runs, firstDark } = runsOf(values, threshold, b);
        const forward = decodeRuns(runs, firstDark);
        if (forward) codes.push(forward);
        const backward = decodeRuns([...runs].reverse(), runs.length % 2 ? firstDark : !firstDark);
        if (backward) codes.push(backward);
      }
    }
  }
  return codes;
}

// The code read most often across several rows of a frame, and how many reads agree.
export function readRows(rows) {
  const votes = new Map();
  for (const row of rows) {
    for (const code of new Set(readRow(row))) votes.set(code, (votes.get(code) || 0) + 1);
  }
  let best = null;
  for (const [code, count] of votes) if (!best || count > best.votes) best = { code, votes: count };
  return best;
}
