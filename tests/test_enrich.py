"""Tests for the matching rules in scripts/enrich.py (no network)."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402
import enrich  # noqa: E402
import goodreads_isbns  # noqa: E402


class AuthorMatchTest(unittest.TestCase):
    def test_same_author_written_differently(self):
        pairs = [
            ("برتراند راسل", "برتراند رسل"),  # a long vowel more or less
            ("د. طارق السويدان", "طارق السويدان"),  # a title
            ("Charles Dickens", "Dickens, Charles ..."),  # surname first, cut off
            ("Charles Dickens", "Dickens Charles"),  # surname first, no comma
            ("F. Scott Fitzgerald", "Scott Fitzgerald,..."),
            ("Daron Acemoglu, James A. Robinson", "Acemoglu Professo..."),
            ("طه حسين", "طه حسين Taha Hussein"),  # both scripts in one string
            ("علي لفته سعيد", "علي سعيد لفته"),  # name parts in another order
            ("", "anyone"),  # no author to compare
        ]
        for ours, theirs in pairs:
            with self.subTest(ours=ours, theirs=theirs):
                self.assertTrue(enrich.author_matches(ours, [theirs]))

    def test_a_shared_first_name_is_not_enough(self):
        # Wrong matches the first rule let through: محمود loses its و and looks like محمد.
        pairs = [
            ("مصطفى محمود", "محمد جلال اللقاني"),
            ("مصطفى محمود", "محمد الكومي"),
            ("عبد العزيز آل محمود", "علي محمد علي"),
            ("مصطفى محمود", "عباس محمود العقاد"),  # both wrote «الله»
            ("مصطفى محمود", "شمس، محمد رضا"),
        ]
        for ours, theirs in pairs:
            with self.subTest(ours=ours, theirs=theirs):
                self.assertFalse(enrich.author_matches(ours, [theirs]))

    def test_open_library_gives_a_list_of_names(self):
        self.assertTrue(enrich.author_matches("Daron Acemoglu، James Robinson", ["James A. Robinson", "Daron Acemoglu"]))
        self.assertFalse(enrich.author_matches("Charles Dickens", ["Wilkie Collins"]))


class TitleMatchTest(unittest.TestCase):
    def test_titles(self):
        self.assertTrue(enrich.title_matches("الفتنة الكبرى: عثمان", "الفتنة الكبرى ؛ عثمان"))
        self.assertTrue(enrich.title_matches("الإخوة كارامازوف", "الأخوة كارامازوف"))
        self.assertFalse(enrich.title_matches("الله", "الله والإنسان والتاريخ في رحلة طويلة"))

    def test_a_title_the_store_cut_off(self):
        self.assertTrue(enrich.truncated_title_matches("الرحلة العجيبة للفقير الذي ظل حبيساً في خزانة إيكيا",
                                                       "الرحلة العجيبة للفقير الذي ظل حبيساً..."))
        self.assertFalse(enrich.truncated_title_matches("الإخوة كارامازوف", "الإخوة كارامازوف - الجزء الراب..."))


class VolumesAndSetsTest(unittest.TestCase):
    def test_a_title_naming_a_set_is_another_book(self):
        self.assertFalse(enrich.title_matches("مباريات الجوع", "ثلاثية مباريات الجوع"))
        self.assertFalse(enrich.title_matches("شيرلوك هولمز: الأعمال الكاملة", "مغامرات شيرلوك هولمز"))
        self.assertFalse(enrich.truncated_title_matches("مباريات الجوع", "ثلاثية مباريات الجوع - الكتاب..."))
        self.assertTrue(enrich.title_matches("أعمال الهايكو الكاملة", "أعمال الهايكو الكاملة"))

    def test_subtitles_after_a_colon(self):
        self.assertTrue(enrich.title_matches("One Summer: America 1927", "One Summer"))
        self.assertTrue(enrich.title_matches("الحنظل والرحيق: رؤى وهواجس", "الحنظل والرحيق"))
        self.assertFalse(enrich.title_matches("2001: A Space Odyssey", "2001: The Final Odyssey"))

    def test_volumes_named_after_a_colon(self):
        def book(title, vol):
            return bd.Book(0, title, "عبد الرحمن منيف", vol, "التنوير", "رواية", "1-1", "")

        series = enrich.find_series([book("مدن الملح: التيه", "1"), book("مدن الملح: الأخدود", "2"),
                                     book("الحنظل والرحيق: رؤى وهواجس", "")])
        self.assertEqual(series, {enrich.series_key("مدن الملح: التيه", "عبد الرحمن منيف")})
        self.assertFalse(enrich.title_matches("مدن الملح: التيه", "مدن الملح", series=True))
        self.assertTrue(enrich.title_matches("مدن الملح: التيه", "مدن الملح - التيه", series=True))
        self.assertTrue(enrich.title_matches("أسفار مدينة الطين: سِفر التبّة", "أسفار مدينة الطين 2: سفر التبة", series=True))
        self.assertFalse(enrich.title_matches("مدن الملح: التيه", "مدن الملح: الأخدود", series=True))
        self.assertTrue(enrich.title_matches("الفتنة الكبرى: عثمان", "الفتنة الكبرى ؛ عثمان", series=True))
        self.assertFalse(enrich.truncated_title_matches("مدن الملح: التيه", "مدن الملح - الجزء ال...", series=True))


class WikipediaExcerptTest(unittest.TestCase):
    def test_whole_sentences_up_to_the_limit(self):
        short = "الهورلا هي قصة رعب قصيرة ألّفها الكاتب الفرنسي غي دو موباسان سنة 1887م."
        self.assertEqual(enrich.excerpt(short), short)
        sentence = "هذه جملة طويلة بعض الشيء عن الكتاب وموضوعه. "
        text = sentence * 20
        out = enrich.excerpt(text)
        self.assertLessEqual(len(out), enrich.EXCERPT_MAX)
        self.assertTrue(out.endswith("."))
        one_long = "كلمة " * 200
        out = enrich.excerpt(one_long)
        self.assertTrue(out.endswith("…"))
        self.assertLessEqual(len(out), enrich.EXCERPT_MAX + 1)


class WikipediaArticleTest(unittest.TestCase):
    """_first_article with Wikidata and Wikipedia answered here, not over the network."""
    NOVEL = {"claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q7725634"}}}}],
                        "P50": [{"mainsnak": {"datavalue": {"value": {"id": "Q2"}}}}]},
             "labels": {"ar": {"value": "عالم بلا خرائط"}}, "sitelinks": {"arwiki": {"title": "عالم بلا خرائط"}}}
    AUTHOR = {"labels": {"ar": {"value": "عبد الرحمن منيف"}}}

    def first_article(self, summary):
        def entities(ids, props):
            return {"Q1": self.NOVEL} if "Q1" in ids else {"Q2": self.AUTHOR}
        book = bd.Book(1, "عالم بلا خرائط", "عبد الرحمن منيف", "", "", "رواية", "1-1", "")
        with mock.patch.object(enrich, "_entities", entities), mock.patch.object(enrich, "time"), \
                mock.patch.object(enrich, "get_json", return_value=summary):
            return enrich._first_article(book, book.title, "ar", ["Q1"])

    def test_a_sitelink_that_redirects_elsewhere_is_not_the_book(self):
        text = "عالم بلا خرائط رواية مشتركة كتبها عبد الرحمن منيف وجبرا إبراهيم جبرا، صدرت سنة 1982."
        found = self.first_article({"type": "standard", "title": "عالم بلا خرائط", "extract": text,
                                    "titles": {"normalized": "عالم بلا خرائط"}})
        self.assertEqual(found["page"], "عالم بلا خرائط")
        listing = "هذه قائمة ببعض مؤلفات الكاتب الفلسطيني جبرا إبراهيم جبرا، مرتبة حسب سنة النشر."
        self.assertIsNone(self.first_article({"type": "standard", "title": "قائمة مؤلفات جبرا إبراهيم جبرا",
                                              "extract": listing,
                                              "titles": {"normalized": "قائمة مؤلفات جبرا إبراهيم جبرا"}}))
        # Another item for the novel links straight to the list page.
        self.NOVEL = {**self.NOVEL, "sitelinks": {"arwiki": {"title": "قائمة مؤلفات جبرا إبراهيم جبرا"}}}
        self.assertIsNone(self.first_article({"type": "standard", "title": "قائمة مؤلفات جبرا إبراهيم جبرا",
                                              "extract": listing,
                                              "titles": {"normalized": "قائمة مؤلفات جبرا إبراهيم جبرا"}}))


    def test_a_series_is_the_book_only_under_its_own_name(self):
        series = {"claims": {"P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q277759"}}}}],
                             "P50": [{"mainsnak": {"datavalue": {"value": {"id": "Q2"}}}}]},
                  "labels": {"ar": {"value": "عبقريات العقاد الإسلامية"}},
                  "aliases": {"ar": [{"value": "عبقرية عمر"}, {"value": "عبقرية محمد"}]},
                  "sitelinks": {"arwiki": {"title": "عبقريات العقاد الإسلامية"}}}
        summary = {"type": "standard", "title": "عبقريات العقاد الإسلامية",
                   "titles": {"normalized": "عبقريات العقاد الإسلامية"},
                   "extract": "عبقريات العقاد الإسلامية هي سلسلة من مؤلفات الكاتب عباس محمود العقاد."}
        author = {"labels": {"ar": {"value": "عباس محمود العقاد"}}}

        def find(title):
            book = bd.Book(1, title, "عباس محمود العقاد", "", "", "", "1-1", "")
            with mock.patch.object(enrich, "_entities", lambda ids, props: {"Q1": series} if "Q1" in ids
                                   else {"Q2": author}), \
                    mock.patch.object(enrich, "time"), mock.patch.object(enrich, "get_json", return_value=summary):
                return enrich._first_article(book, title, "ar", ["Q1"])
        self.assertIsNone(find("عبقرية عمر"))
        self.assertEqual(find("عبقريات العقاد الإسلامية")["page"], "عبقريات العقاد الإسلامية")


class OpenLibraryIsbnTest(unittest.TestCase):
    """Open Library asked by an ISBN from the Goodreads datasets, with no network."""
    BOOK = bd.Book(1, "One Summer: America 1927", "Bill Bryson", "", "", "", "1-1", "")

    def lookup(self, doc, edition=None):
        def answer(url, params, **_):
            if url == enrich.OL_SEARCH:
                return {"docs": [doc]} if params.get("q", "").startswith("isbn:") else {"docs": []}
            return edition or {}
        with mock.patch.object(enrich, "isbns_for", return_value=["9780767919401"]), \
                mock.patch.object(enrich, "get_json", side_effect=answer), mock.patch.object(enrich, "time"):
            return enrich.openlibrary_lookup(self.BOOK)["match"]

    def test_an_isbn_finds_the_work_the_title_search_missed(self):
        doc = {"key": "/works/OL1W", "title": "One Summer", "author_name": ["Bill Bryson"],
               "ratings_average": 4.42, "ratings_count": 12}
        found = self.lookup(doc, {"works": [{"key": "/works/OL1W"}], "covers": [-1, 123]})
        self.assertEqual((found["work"], found["via"], found["cover"], found["rating"]), ("/works/OL1W", "isbn", 123, 4.42))
        cached = {"title": "One Summer: America 1927", "author": "Bill Bryson"}
        self.assertTrue(enrich.SOURCES["openlibrary"][3](cached, found))  # kept on the next run
        # Another work's edition gives no cover; another author or another book, no match.
        self.assertIsNone(self.lookup(doc, {"works": [{"key": "/works/OL2W"}], "covers": [123]})["cover"])
        self.assertIsNone(self.lookup({**doc, "author_name": ["Someone Else"]}))
        self.assertIsNone(self.lookup({**doc, "title": "A Short History of Nearly Everything"}))

    def test_goodreads_isbns_are_cleaned_and_need_an_author(self):
        self.assertEqual(goodreads_isbns.clean_isbn("978-0-09-944842-6"), "9780099448426")
        self.assertEqual(goodreads_isbns.clean_isbn("014044926x"), "014044926X")
        self.assertIsNone(goodreads_isbns.clean_isbn(""))
        self.assertIsNone(goodreads_isbns.clean_isbn("12345"))
        books = [("k1", bd.Book(1, "كتاب التلوين: مستوى أول", "", "", "", "", "1-1", "")),
                 ("k2", bd.Book(2, "لغز الموت", "مصطفى محمود", "", "", "", "1-1", ""))]
        self.assertEqual([w[0] for ws in goodreads_isbns.catalogue_index(books).values() for w in ws], ["k2"])


class StoreCardTest(unittest.TestCase):
    def test_full_author_from_the_book_page(self):
        page = ('<script type="application/ld+json">{"@type": "Book", "name": "الوزير المرافق",'
                ' "author": {"@type": "Person", "name": "لـ غازي بن عبد الرحمن القصيبي"}}</script>')
        self.assertEqual(enrich.nwf_authors(page), "غازي بن عبد الرحمن القصيبي")
        # The search result had cut it to «غازي بن عبد الرحم...», which does not match.
        self.assertFalse(enrich.author_matches("غازي القصيبي", ["غازي بن عبد الرحم..."]))
        self.assertTrue(enrich.author_matches("غازي القصيبي", [enrich.nwf_authors(page)]))
        two = ('<script type="application/ld+json">{"@type": "Book", "author": [{"name": "لـ أ"},'
               ' {"name": "لـ ب"}]}</script>')
        self.assertEqual(enrich.nwf_authors(two), "أ، ب")
        self.assertEqual(enrich.nwf_authors("<html></html>"), "")

    def test_full_title_markup_is_removed(self):
        self.assertEqual(enrich.text_of("<t style='display: inline-block; direction: ltr;'>روميو وجولييت</t>"),
                         "روميو وجولييت")


    def test_availability_and_an_in_stock_edition(self):
        def card(item, publisher, price, sold_out=False):
            avail = ("<div class='row bavail'><b>توفر الكتاب: </b><span style='color:red'>نافـد</span></div>"
                     if sold_out else "<div class='row bavail'></div>")
            return (f"<div class='book-card'><a href='itempage.aspx?id={item}&search=books'></a>"
                    f"<div class='book-main'><b><a href='x'>الأيام</a></b><div class='author-locate'>"
                    f"<span>لـ طه حسين</span> | {publisher} |ورقي غلاف عادي</div>{avail}</div>"
                    f"<b class='ourprice' style=''>{price} QAR </b><span class='marketprice'>99.00 QAR </span></div>")
        page = card("a1", "دار موكابوك", "40.04", sold_out=True) + card("a2", "الكرمة", "29.12") + card("a3", "دار المعرفة", "45.50")
        cards = enrich.nwf_cards(page)
        self.assertEqual([c["availability"] for c in cards], ["نافد", "", ""])
        self.assertEqual([enrich.nwf_in_stock(c["availability"]) for c in cards], [False, True, True])
        self.assertTrue(enrich.nwf_in_stock("يتوفر في 48 ساعة"))
        self.assertFalse(enrich.nwf_in_stock("غير متوفر حالياً"))
        book = bd.Book(0, "الأيام", "طه حسين", "", "دار موكابوك", "", "", "")
        with mock.patch.object(enrich, "get_text", return_value=page), mock.patch.object(enrich, "time"), \
                mock.patch.object(enrich, "nwf_item", return_value={"isbn": "9789771234567"}):
            match = enrich.neelwafurat_lookup(book)["match"]
        self.assertEqual((match["id"], match["edition"], match["availability"]), ("a1", True, "نافد"))
        self.assertEqual(match["inStockElsewhere"]["id"], "a2")  # the cheapest edition in stock

    def test_only_printed_listings_count(self):
        # The store sells e-books, audiobooks and discs under the same title (24 Dec 2026).
        for binding in ("كتاب إلكتروني/epub ( جميع الأنواع )", "كتاب إلكتروني/pdf", "كتاب مسموع", "CD/Cassette"):
            self.assertFalse(enrich.on_paper(binding), binding)
        for binding in ("ورقي غلاف عادي", "ورقي غلاف فني ( جميع الأنواع )", "", None):
            self.assertTrue(enrich.on_paper(binding), binding)

        def card(item, publisher, binding, price):
            return (f"<div class='book-card'><a href='itempage.aspx?id={item}&search=books'></a>"
                    f"<div class='book-main'><b><a href='x'>الأيام</a></b><div class='author-locate'>"
                    f"<span>لـ طه حسين</span> | {publisher} |{binding}</div><div class='row bavail'></div></div>"
                    f"<b class='ourprice' style=''>{price} QAR </b></div>")
        page = card("a1", "الكرمة", "كتاب إلكتروني/epub", "10.92") + card("a2", "الكرمة", "ورقي غلاف عادي", "29.12")
        book = bd.Book(0, "الأيام", "طه حسين", "", "الكرمة", "", "", "")
        with mock.patch.object(enrich, "get_text", return_value=page), mock.patch.object(enrich, "time"), \
                mock.patch.object(enrich, "nwf_item", return_value={}):
            self.assertEqual(enrich.neelwafurat_lookup(book)["match"]["id"], "a2")
        with mock.patch.object(enrich, "get_text", return_value=card("a1", "الكرمة", "كتاب مسموع", "54.60")), \
                mock.patch.object(enrich, "time"):
            self.assertIsNone(enrich.neelwafurat_lookup(book)["match"])
        still_matches = enrich.SOURCES["neelwafurat"][3]
        entry = {"title": "الأيام", "author": "طه حسين"}
        self.assertTrue(still_matches(entry, {"title": "الأيام", "author": "طه حسين", "binding": "ورقي غلاف عادي"}))
        self.assertFalse(still_matches(entry, {"title": "الأيام", "author": "طه حسين", "binding": "كتاب مسموع"}))


class ArchiveTest(unittest.TestCase):
    """The lookup from Nasser's local copy of the store (enrich.py neelwafurat --archive)."""

    def setUp(self):
        import sqlite3
        import tempfile
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "nwf.sqlite"
        con = sqlite3.connect(self.path)
        con.execute("CREATE TABLE listings (url, title, author, publisher, format, price, currency, cover_url, "
                    "availability, isbn, isbn_norm, pages, rank, detail_fetched_at, listing_id, size, volumes)")
        con.execute("CREATE VIRTUAL TABLE listings_fts USING fts5(title)")
        rows = [
            ("https://www.neelwafurat.com/itempage.aspx?id=lbb1-11&search=books", "دلشاد ؛ سيرة الجوع والشبع",
             "بشرى خلفان", "منشورات تكوين", "ورقي", 57.06, "QAR", "https://www.neelwafurat.com/images/a.jpg",
             None, "978-9921-72377-9", "9789921723779", 576, 1942, "2026-12-20T10:00:00Z", "lbb11", "21×14", 1),
            ("https://www.neelwafurat.com/itempage.aspx?id=egb2-22&search=books", "دلشاد", "بشرى خلفان",
             "دار الشروق", "ورقي", 40.0, "QAR", "https://www.neelwafurat.com/images/nopic.gif",
             "نافـد (بإمكانك إضافته إلى عربة التسوق)", None, None, None, 800, "2026-12-21T10:00:00Z", "egb22", "24×17", 1),
            ("https://www.neelwafurat.com/itempage.aspx?id=lbb3-33&search=books", "دلشاد", "كاتب آخر",
             "دار أخرى", "ورقي", 10.0, "QAR", None, None, None, None, None, 5, "2026-12-21T10:00:00Z", "lbb33", "", 1),
            ("https://www.neelwafurat.com/itempage.aspx?id=lbb4-44&search=books", "سيدات القمر", "جوخة الحارثي",
             "دار الآداب", "كتاب إلكتروني/epub", 20.0, "QAR", "https://www.neelwafurat.com/images/e.jpg", None,
             "9789953895567", "9789953895567", 230, 60, "2026-12-20T10:00:00Z", "lbb44", "", 1),
            ("https://www.neelwafurat.com/itempage.aspx?id=lbb4-45&search=books", "سيدات القمر", "جوخة الحارثي",
             "دار الآداب", "ورقي غلاف عادي", 36.4, "QAR", None, None, None, None, None, 900, "2026-12-20T10:00:00Z",
             "lbb45", "21×14", 1),
            ("https://www.neelwafurat.com/itempage.aspx?id=lbb5-55&search=books", "نارنجة", "جوخة الحارثي",
             "دار الآداب", "كتاب مسموع", 54.6, "QAR", None, None, None, None, None, None, "2026-12-20T10:00:00Z", "lbb55", "", 1),
        ]
        con.executemany("INSERT INTO listings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.execute("INSERT INTO listings_fts(rowid, title) SELECT rowid, title FROM listings")
        con.commit()
        con.close()
        enrich._ARCHIVE.clear()
        enrich._PREVIOUS.clear()
        self.patch = mock.patch.object(enrich, "ARCHIVE", self.path)
        self.patch.start()
        enrich.archive_open(self.path)

    def tearDown(self):
        self.patch.stop()
        enrich._STORE.clear()
        enrich._ARCHIVE["con"].close()
        enrich._ARCHIVE.clear()
        self.dir.cleanup()

    def test_same_edition_with_isbn_pages_and_the_works_best_rank(self):
        book = bd.Book(0, "دلشاد: سيرة الجوع والشبع", "بشرى خلفان", "", "منشورات تكوين", "", "", "")
        result = enrich.archive_lookup(book)
        match = result["match"]
        self.assertEqual((match["id"], match["edition"], match["isbn"], match["pages"]), ("lbb1-11", True, "9789921723779", 576))
        self.assertEqual(match["rank"], 800)  # the work's best listing; another author's «دلشاد» is not it
        self.assertEqual(result["checked"], "2026-12-21")
        self.assertNotIn("seen", match)

    def test_size_and_pages_for_the_weight(self):
        self.assertEqual(enrich.listing_key("egb3255-5003254"), "egb5003254")
        dilshad = bd.Book(0, "دلشاد", "بشرى خلفان", "", "دار الشروق", "", "", "")
        key = bd.edition_key(dilshad.title, dilshad.author, dilshad.publisher)
        # The wished edition's listing has no page count: the in-stock edition beside it gives one.
        enrich._STORE.update({"neelwafurat": {key: {"id": "egb2-22", "edition": True,
                                                    "inStockElsewhere": {"id": "lbb1-11"}}},
                              "neelwafurat-manual": {}})
        self.assertEqual(enrich.specs_lookup(dilshad)["match"],
                         {"id": "lbb1-11", "size": "21×14", "binding": "ورقي", "volumes": 1, "pages": 576,
                          "basis": "otherEdition"})
        # The store page's page count stands in for the archive's missing one.
        enrich._STORE["neelwafurat"][key] = {"id": "egb2-22", "edition": True, "pages": 300}
        self.assertEqual(enrich.specs_lookup(dilshad)["match"]["pages"], 300)
        self.assertEqual(enrich.specs_lookup(dilshad)["match"]["basis"], "edition")
        # No store entry at all: the work's other editions in the archive.
        enrich._STORE["neelwafurat"].clear()
        match = enrich.specs_lookup(dilshad)["match"]
        self.assertEqual((match["id"], match["pages"], match["basis"]), ("lbb1-11", 576, "otherEdition"))
        nothing = bd.Book(0, "كتاب غير موجود", "مؤلف ما", "", "", "", "", "")
        self.assertEqual(enrich.specs_lookup(nothing), {"match": None})

    def test_sold_out_wording_and_missing_cover(self):
        self.assertEqual(enrich.archive_availability("نافـد (بإمكانك إضافته إلى عربة التسوق)"), "نافد")
        self.assertEqual(enrich.archive_availability(None), "")
        self.assertTrue(enrich.nwf_in_stock(enrich.archive_availability("يتوفر عادة في غضون أسبوعين")))
        book = bd.Book(0, "دلشاد", "بشرى خلفان", "", "دار الشروق", "", "", "")
        match = enrich.archive_lookup(book)["match"]
        self.assertEqual((match["id"], match["availability"], match["cover"]), ("egb2-22", "نافد", None))
        self.assertEqual(match["inStockElsewhere"]["id"], "lbb1-11")
        self.assertEqual(match["otherCover"], "https://www.neelwafurat.com/images/a.jpg")

    def test_an_ebook_gives_way_to_the_printed_book(self):
        book = bd.Book(0, "سيدات القمر", "جوخة الحارثي", "", "دار الآداب", "", "", "")
        key = bd.edition_key(book.title, book.author, book.publisher)
        ebook = {"id": "lbb4-44", "title": book.title, "author": book.author, "publisher": "دار الآداب",
                 "binding": "كتاب إلكتروني/epub", "price": 20.0, "edition": True, "isbn": "9789953895567", "pages": 230,
                 "cover": "https://www.neelwafurat.com/images/e.jpg"}
        enrich._PREVIOUS[key] = {"title": book.title, "author": book.author, "publisher": book.publisher, "match": ebook}
        match = enrich.archive_lookup(book)["match"]
        self.assertEqual((match["id"], match["price"], match["edition"]), ("lbb4-45", 36.4, True))
        self.assertNotIn("isbn", match)  # the e-book's number and page count are not the printed book's
        self.assertNotIn("pages", match)
        self.assertEqual(match["otherCover"], "https://www.neelwafurat.com/images/e.jpg")  # its picture is
        self.assertEqual(match["rank"], 60)  # popularity counts every format, as before
        # Only an audiobook is sold: no link and no price, just the picture an earlier lookup had.
        other = bd.Book(0, "نارنجة", "جوخة الحارثي", "", "دار الآداب", "", "", "")
        self.assertEqual(enrich.archive_lookup(other), {"match": None})
        enrich._PREVIOUS[bd.edition_key(other.title, other.author, other.publisher)] = {"match": {
            **ebook, "id": "lbb5-55", "title": other.title, "binding": "كتاب مسموع"}}
        left = enrich.archive_lookup(other)["match"]
        self.assertEqual((left.get("id"), left.get("price"), left["edition"]), (None, None, False))
        self.assertEqual(left["otherCover"], "https://www.neelwafurat.com/images/e.jpg")

    def test_an_earlier_store_match_is_kept_when_the_archive_has_none(self):
        book = bd.Book(0, "كتاب غير موجود", "مؤلف ما", "", "دار ما", "", "", "")
        old = {"title": book.title, "author": book.author, "publisher": book.publisher, "checked": "2026-12-19",
               "match": {"id": "lbb9-99", "edition": True, "isbn": "9789953582399"}}
        enrich._PREVIOUS[bd.edition_key(book.title, book.author, book.publisher)] = old
        self.assertEqual(enrich.archive_lookup(book), {"checked": "2026-12-19", "match": old["match"]})


if __name__ == "__main__":
    unittest.main()
