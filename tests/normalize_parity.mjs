// Checks that the site's normalize() (site/js/normalize.js) gives exactly the
// search key the Python build wrote for every book.  Run: node tests/normalize_parity.mjs
import { readFileSync } from 'node:fs';
import { normalize } from '../site/js/normalize.js';

const pairs = [
  ['الساعة الخامسة والعشرون', 'ساعه خامسه وعشرون'],
  ['أحلام مستغانمي', 'احلام مستغانمي'],
];
let failures = 0;
for (const [written, typed] of pairs) {
  if (normalize(written) !== normalize(typed)) {
    console.error(`Pair differs: ${written} -> ${normalize(written)} / ${typed} -> ${normalize(typed)}`);
    failures++;
  }
}

const { books } = JSON.parse(readFileSync(new URL('../site/data/books.json', import.meta.url), 'utf8'));
for (const b of books) {
  const key = normalize(`${b.title} ${b.author ?? ''}`);
  if (key !== b.key) {
    if (failures < 10) console.error(`Key differs for ${b.title}: ${JSON.stringify(key)} vs ${JSON.stringify(b.key)}`);
    failures++;
  }
}
if (failures) {
  console.error(`${failures} mismatches.`);
  process.exit(1);
}
console.log(`normalize.js matches the build for all ${books.length} books and the spec pairs.`);
