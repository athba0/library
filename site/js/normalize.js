// Search normalization. Must give the same result as normalize() in
// scripts/build_data.py and as the Sheet's Search key column (see CLAUDE.md).

const MARKS = /[\u064B-\u0652\u0640]/g; // tashkeel (fathatan to sukun) and tatweel

export function normalize(text) {
  return String(text ?? '')
    .toLowerCase()
    .replace(MARKS, '')
    .replace(/[أإآ]/g, 'ا')
    .replace(/ة/g, 'ه')
    .replace(/ى/g, 'ي')
    .split('ال').join(''); // every "ال", anywhere, as the Sheet does
}

export function queryTokens(query) {
  return normalize(query).split(/\s+/).filter(Boolean);
}

// Every word of the query appears somewhere in the key, in any order.
export function matches(key, tokens) {
  return tokens.every((t) => key.includes(t));
}
