// ISBNs typed or scanned on «هل عندي؟». books.json holds them as digits only:
// 13 digits, or 10 for some older books (the last may be X).

// An EAN-13 (and so an ISBN-13) is valid when its weighted digits add up to a multiple of 10.
export function validEan13(code) {
  if (!/^\d{13}$/.test(code)) return false;
  let sum = 0;
  for (let i = 0; i < 13; i++) sum += Number(code[i]) * (i % 2 ? 3 : 1);
  return sum % 10 === 0;
}

function validIsbn10(code) {
  if (!/^\d{9}[\dX]$/.test(code)) return false;
  let sum = 0;
  for (let i = 0; i < 10; i++) sum += (code[i] === 'X' ? 10 : Number(code[i])) * (10 - i);
  return sum % 11 === 0;
}

// The ISBN-13 form of a valid ISBN (an ISBN-10 gains 978 and a new check digit), or ''.
export function toIsbn13(isbn) {
  const code = String(isbn ?? '').replace(/[\s-]/g, '').toUpperCase();
  if (code.length === 13) return validEan13(code) && /^97[89]/.test(code) ? code : '';
  if (code.length !== 10 || !validIsbn10(code)) return '';
  const body = `978${code.slice(0, 9)}`;
  let sum = 0;
  for (let i = 0; i < 12; i++) sum += Number(body[i]) * (i % 2 ? 3 : 1);
  return body + ((10 - (sum % 10)) % 10);
}

// What a search box query says about ISBNs:
//   null                   not an ISBN (search titles and authors as usual; «1984» is a title);
//   { isbn: '978…' }       a valid ISBN, in its 13-digit form;
//   { partial: true }      11 or 12 digits, so the visitor is still typing one;
//   { bad: true }          10 or 13 digits that are not a valid ISBN.
export function readIsbnQuery(query) {
  const code = String(query ?? '').trim().replace(/[\s-]/g, '').toUpperCase();
  if (!/^\d{9,12}[\dX]$/.test(code)) return null;
  if (code.length === 11 || code.length === 12) return { partial: true };
  const isbn = toIsbn13(code);
  return isbn ? { isbn } : { bad: true };
}
