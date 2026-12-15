// UI strings in Arabic (default) and English, plus number and plural helpers.

const STORAGE_KEY = 'library.lang';
export let lang = localStorage.getItem(STORAGE_KEY) === 'en' ? 'en' : 'ar';

const numbers = new Intl.NumberFormat('en-US');
export const fmt = (n) => numbers.format(n);

const arPlural = new Intl.PluralRules('ar');

function arCount(n, forms) {
  const [zero, one, two, few, many, other] = forms;
  switch (arPlural.select(n)) {
    case 'zero': return zero;
    case 'one': return one;
    case 'two': return two;
    case 'few': return `${fmt(n)} ${few}`;
    case 'many': return `${fmt(n)} ${many}`;
    default: return `${fmt(n)} ${other}`;
  }
}

const S = {
  ar: {
    skip: 'تخطَّ إلى المحتوى',
    sections: 'الأقسام',
    'nav.library': 'المكتبة',
    'nav.own': 'هل عندي؟',
    'nav.wishlist': 'الأمنيات',
    'nav.shelves': 'الخزائن',
    'nav.stats': 'إحصاءات',
    'nav.next': 'ماذا أقرأ؟',
    switchLang: 'English',
    switchLangLabel: 'Switch to English',
    loading: 'جارٍ التحميل…',
    loadError: 'تعذّر تحميل بيانات المكتبة. أعد تحميل الصفحة بعد قليل.',
    updated: (d) => `آخر تحديث للقائمة: ${d}`,
    books: (n) => arCount(n, ['لا كتب', 'كتاب واحد', 'كتابان', 'كتب', 'كتاباً', 'كتاب']),
    ofTotal: (n) => `من أصل ${fmt(n)}`,
    shelf: (c, s) => `خزانة ${c} · رف ${s}`,
    desk: 'على المكتب',
    cabinet: (c) => `خزانة ${c}`,
    vol: (v) => `الجزء ${v}`,
    pages: (n) => arCount(n, ['', 'صفحة واحدة', 'صفحتان', 'صفحات', 'صفحة', 'صفحة']),
    rating: (r) => `★ ${r.toFixed(1)}`,
    ratings: (n) => arCount(n, ['', 'تقييم واحد', 'تقييمان', 'تقييمات', 'تقييماً', 'تقييم']),
    ratingSource: 'متوسط تقييم القرّاء على Open Library',
    read: 'مقروء',
    isbn: 'ردمك',
    store: 'نيل وفرات',
    googleCover: 'الغلاف من Google Books',
    googleCoverTitle: 'غلاف الكتاب وصفحته في Google Books',
    about: 'نبذة',
    aboutCredit: (link) => `مقتطف من مقالة ${link} في ويكيبيديا`,
    licenseUrl: 'https://creativecommons.org/licenses/by-sa/4.0/deed.ar',
    storeTitle: 'صفحة الكتاب في متجر نيل وفرات، وفيها نبذة عنه. السعر هو سعر المتجر الآن لهذه الطبعة.',
    'library.title': 'المكتبة',
    'library.search': 'ابحث بالعنوان أو المؤلف',
    searchHint: 'لا يهم الهمز ولا التاء المربوطة ولا التشكيل: «احمد» تجد «أحمد» و«ساعه» تجد «ساعة».',
    'filter.category': 'التصنيف',
    'filter.clear': 'مسح الاختيار',
    'filter.language': 'اللغة',
    'filter.cabinet': 'الخزانة',
    'filter.all': 'الكل',
    'lang.ar': 'عربي',
    'lang.en': 'إنجليزي',
    'sort.label': 'الترتيب',
    'sort.shelf': 'ترتيب الرفوف',
    'sort.title': 'العنوان',
    'sort.author': 'المؤلف',
    'sort.rating': 'الأعلى تقييماً',
    noResults: 'لا كتب تطابق البحث.',
    'own.title': 'هل عندي هذا الكتاب؟',
    'own.label': 'اكتب عنوان الكتاب أو اسم المؤلف',
    'own.yes': 'نعم، في المكتبة',
    'own.no': 'ليس في المكتبة',
    'own.noDetail': 'لم أجد كتاباً بهذا العنوان أو لهذا المؤلف.',
    'own.onWishlist': 'وهو في قائمة الأمنيات، فهو هدية مناسبة.',
    'own.more': (n) => `وغيرها ${fmt(n)}. أضف كلمة لتضييق البحث.`,
    'wish.title': 'قائمة الأمنيات',
    'wish.intro': 'كتب أتمنى أن أقتنيها. إن أردت أن تهديني كتاباً فاختر من هنا، والأهم أولاً.',
    'wish.showDone': (n) => `إظهار ما اشتُري أو ما هو في المكتبة (${fmt(n)})`,
    'wish.high': 'أولوية عالية',
    'wish.medium': 'أولوية متوسطة',
    'wish.low': 'أولوية منخفضة',
    'wish.bought': 'تم شراؤه',
    'wish.owned': 'موجود في المكتبة',
    'wish.price': (p) => `نحو ${fmt(p)} ج.م`,
    'wish.priceNote': 'السعر الأول تقدير بالجنيه المصري. وحيث يبيع نيل وفرات الطبعة نفسها يظهر سعره مع رابط إليه، ويُحوَّل إلى الجنيه تقريباً.',
    'wish.estimateTitle': 'سعر تقديري',
    'wish.approxEgp': (p) => `نحو ${fmt(p)} ج.م`,
    'wish.checked': (d) => `السعر كما ظهر في نيل وفرات يوم ${d}`,
    'wish.groupBy': 'التجميع حسب',
    'wish.byPriority': 'الأولوية',
    'wish.byPublisher': 'دار النشر',
    'wish.noPublisher': 'دار النشر غير محددة',
    'wish.empty': 'لا شيء في القائمة الآن.',
    'shelves.title': 'الخزائن',
    'shelves.hint': 'الرف 1 هو الأعلى. اختر رفاً لترى كتبه بترتيبها.',
    'shelves.cell': (c, s, n) => `خزانة ${c}، رف ${s}: ${S.ar.books(n)}`,
    'shelves.pick': 'اختر رفاً من الخزائن أعلاه.',
    'shelves.empty': 'لا كتب على هذا الرف.',
    'shelves.dvd': 'الخزانة 6 للأقراص المدمجة، وليست في القائمة.',
    'stats.title': 'إحصاءات',
    'stats.books': 'كتاب',
    'stats.authors': 'مؤلف',
    'stats.publishers': 'دار نشر',
    'stats.categories': 'تصنيف',
    'stats.languages': 'العربية والإنجليزية',
    'stats.perCategory': 'الكتب حسب التصنيف',
    'stats.topAuthors': 'أكثر المؤلفين حضوراً',
    'stats.share': (n, p) => `${fmt(n)} (${p}٪)`,
    'next.title': 'ماذا أقرأ بعد ذلك؟',
    'next.intro': 'الكتب غير المقروءة مرتبةً بتقييم القرّاء على Open Library. التقييم المبني على أصوات قليلة يُحسب بوزن أقل.',
    'next.noneRead': 'لم يُعلَّم أي كتاب بأنه مقروء بعد، لذا تظهر كل الكتب.',
    'next.count': (rated, unread) => `${S.ar.books(rated)} لها تقييم من أصل ${fmt(unread)} غير مقروءة.`,
    'next.empty': 'لا كتب مقيّمة تطابق هذا الاختيار.',
    'next.random': 'اختر لي كتاباً عشوائياً',
    'next.randomHint': 'من كل الكتب غير المقروءة بهذا الاختيار، مقيّمةً أو لا.',
  },
  en: {
    skip: 'Skip to content',
    sections: 'Sections',
    'nav.library': 'Library',
    'nav.own': 'Do I own it?',
    'nav.wishlist': 'Wishlist',
    'nav.shelves': 'Shelves',
    'nav.stats': 'Stats',
    'nav.next': 'Read next',
    switchLang: 'العربية',
    switchLangLabel: 'التبديل إلى العربية',
    loading: 'Loading…',
    loadError: "Couldn't load the library data. Reload the page in a moment.",
    updated: (d) => `List last updated ${d}`,
    books: (n) => (n === 1 ? '1 book' : `${fmt(n)} books`),
    ofTotal: (n) => `of ${fmt(n)}`,
    shelf: (c, s) => `Cabinet ${c} · Shelf ${s}`,
    desk: 'Desk stack',
    cabinet: (c) => `Cabinet ${c}`,
    vol: (v) => `vol. ${v}`,
    pages: (n) => (n === 1 ? '1 page' : `${fmt(n)} pages`),
    rating: (r) => `★ ${r.toFixed(1)}`,
    ratings: (n) => (n === 1 ? '1 rating' : `${fmt(n)} ratings`),
    ratingSource: "Readers' average rating on Open Library",
    read: 'Read',
    isbn: 'ISBN',
    store: 'Neel wa Furat',
    googleCover: 'Cover from Google Books',
    googleCoverTitle: "The book's cover and page on Google Books",
    about: 'About',
    aboutCredit: (link) => `Excerpt from the Wikipedia article ${link}`,
    licenseUrl: 'https://creativecommons.org/licenses/by-sa/4.0/',
    storeTitle: "The book's page at the Neel wa Furat store, with a description. The price is the store's current price for this edition.",
    'library.title': 'Library',
    'library.search': 'Search by title or author',
    searchHint: 'Arabic spelling variants still match: hamza forms, taa marbuta, alef maqsura and diacritics.',
    'filter.category': 'Category',
    'filter.clear': 'Clear selection',
    'filter.language': 'Language',
    'filter.cabinet': 'Cabinet',
    'filter.all': 'All',
    'lang.ar': 'Arabic',
    'lang.en': 'English',
    'sort.label': 'Sort',
    'sort.shelf': 'Shelf order',
    'sort.title': 'Title',
    'sort.author': 'Author',
    'sort.rating': 'Highest rated',
    noResults: 'No books match.',
    'own.title': 'Do I own this book?',
    'own.label': 'Type a title or an author',
    'own.yes': "Yes, it's in the library",
    'own.no': 'Not in the library',
    'own.noDetail': 'No book with that title or author.',
    'own.onWishlist': "It's on the wishlist, so it would make a good gift.",
    'own.more': (n) => `…and ${fmt(n)} more. Add a word to narrow it down.`,
    'wish.title': 'Wishlist',
    'wish.intro': "Books I'd love to own. If you're looking for a gift, pick from here, most wanted first.",
    'wish.showDone': (n) => `Show items already bought or in the library (${fmt(n)})`,
    'wish.high': 'High priority',
    'wish.medium': 'Medium priority',
    'wish.low': 'Low priority',
    'wish.bought': 'Bought',
    'wish.owned': 'In the library',
    'wish.price': (p) => `about EGP ${fmt(p)}`,
    'wish.priceNote': 'The first price is an estimate in Egyptian pounds. Where Neel wa Furat sells the same edition, its price is shown with a link, converted roughly to pounds.',
    'wish.estimateTitle': 'Estimated price',
    'wish.approxEgp': (p) => `about EGP ${fmt(p)}`,
    'wish.checked': (d) => `Price as shown on Neel wa Furat on ${d}`,
    'wish.groupBy': 'Group by',
    'wish.byPriority': 'Priority',
    'wish.byPublisher': 'Publisher',
    'wish.noPublisher': 'Publisher not given',
    'wish.empty': 'Nothing on the list right now.',
    'shelves.title': 'Shelves',
    'shelves.hint': 'Shelf 1 is the top shelf. Pick a shelf to see its books in order.',
    'shelves.cell': (c, s, n) => `Cabinet ${c}, shelf ${s}: ${S.en.books(n)}`,
    'shelves.pick': 'Pick a shelf above.',
    'shelves.empty': 'No books on this shelf.',
    'shelves.dvd': 'Cabinet 6 holds DVDs and is not catalogued.',
    'stats.title': 'Stats',
    'stats.books': 'books',
    'stats.authors': 'authors',
    'stats.publishers': 'publishers',
    'stats.categories': 'categories',
    'stats.languages': 'Arabic and English',
    'stats.perCategory': 'Books per category',
    'stats.topAuthors': 'Top authors',
    'stats.share': (n, p) => `${fmt(n)} (${p}%)`,
    'next.title': 'What to read next',
    'next.intro': "Unread books, ranked by readers' ratings on Open Library. A rating from only a few votes counts for less.",
    'next.noneRead': 'No books are marked as read yet, so every book is listed.',
    'next.count': (rated, unread) => `${S.en.books(rated)} with a rating, out of ${fmt(unread)} unread.`,
    'next.empty': 'No rated books match this choice.',
    'next.random': 'Pick one at random',
    'next.randomHint': 'From every unread book in this choice, rated or not.',
  },
};

export function t(key, ...args) {
  const value = S[lang][key] ?? S.ar[key] ?? key;
  return typeof value === 'function' ? value(...args) : value;
}

export function setLang(next) {
  lang = next === 'en' ? 'en' : 'ar';
  localStorage.setItem(STORAGE_KEY, lang);
  document.documentElement.lang = lang;
  document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
}

export function money(amount, currency) {
  const locale = lang === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB';
  try {
    return new Intl.NumberFormat(locale, { style: 'currency', currency }).format(amount);
  } catch {
    return `${fmt(amount)} ${currency}`;
  }
}

export function formatDate(iso) {
  if (!iso) return '';
  const locale = lang === 'ar' ? 'ar-EG-u-nu-latn' : 'en-GB';
  return new Intl.DateTimeFormat(locale, { dateStyle: 'long' }).format(new Date(`${iso}T12:00:00`));
}
