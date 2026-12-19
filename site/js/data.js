// Loads the config and the two datasets built by scripts/build_data.py.

export const data = {
  config: {},
  categories: {},
  books: [],
  wishlist: [],
  updated: '',
};

async function getJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
  return response.json();
}

export async function load() {
  const [config, categories, books, wishlist] = await Promise.all([
    getJSON('config.json'),
    getJSON('categories.json'),
    getJSON('data/books.json'),
    getJSON('data/wishlist.json'),
  ]);
  data.config = config;
  data.categories = categories;
  data.books = books.books;
  data.wishlist = wishlist.items;
  data.updated = books.updated;
}

// The fair's hall maps and stands (see the fair page). Loaded when that page opens.
let fairMap = null;
export async function loadFair() {
  fairMap ??= await getJSON('data/fair.json');
  return fairMap;
}

export const cabinetOf = (book) =>
  book.shelf === 'desk' ? 'desk' : book.shelf ? book.shelf.split('-')[0] : '';

export const CABINETS = ['1', '2', '3', '4', '5', '7', '8', '9'];

// Ranks books by rating without letting one 5-star vote beat a book with a
// hundred 4.3 votes: the average is pulled towards the library's mean rating
// by PRIOR_VOTES imaginary votes (a Bayesian average).
const PRIOR_VOTES = 10;
let meanRating = null;

export function ratingScore(book) {
  if (!book.rating) return 0;
  if (meanRating === null) {
    const rated = data.books.filter((b) => b.rating);
    const votes = rated.reduce((sum, b) => sum + b.ratings, 0);
    meanRating = votes ? rated.reduce((sum, b) => sum + b.rating * b.ratings, 0) / votes : 3.5;
  }
  return (PRIOR_VOTES * meanRating + book.ratings * book.rating) / (PRIOR_VOTES + book.ratings);
}
