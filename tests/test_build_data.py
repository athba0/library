"""Tests for scripts/build_data.py.  Run:  python3 -m unittest discover -s tests -v"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402

try:
    import openpyxl
except ImportError:  # the normalization tests still run
    openpyxl = None


class NormalizeTest(unittest.TestCase):
    def test_spec_pairs(self):
        pairs = [
            ("الساعة الخامسة والعشرون", "ساعه خامسه وعشرون"),
            ("أحلام مستغانمي", "احلام مستغانمي"),
        ]
        for written, typed in pairs:
            with self.subTest(written=written):
                self.assertEqual(" ".join(bd.normalize(written).split()), bd.normalize(typed))
                self.assertTrue(bd.matches(bd.normalize(written), bd.query_tokens(typed)))

    def test_matches_keys_from_the_sheet(self):
        # Title + " " + author and the value the Sheet's Search key column shows.
        cases = [
            ("قرية ستيبانتشيكوفو وسكانها فيودور دوستويفسكي",
             "قريه ستيبانتشيكوفو وسكانها فيودور دوستويفسكي"),
            ("الفقراء فيودور دوستويفسكي", "فقراء فيودور دوستويفسكي"),
            ("قطر الحديثة: قراءة في وثائق سنوات نشأة إمارة آل ثاني 1840-1916 عبد العزيز عبد الغني إبراهيم",
             "قطر حديثه: قراءه في وثائق سنوات نشاه اماره  ثاني 1840-1916 عبد عزيز عبد غني ابراهيم"),
        ]
        for text, key in cases:
            self.assertEqual(bd.normalize(text), key)

    def test_tashkeel_tatweel_and_case(self):
        self.assertEqual(bd.normalize("مُصْطَفَى مـحـمود"), "مصطفي محمود")
        self.assertEqual(bd.normalize("Crime AND Punishment"), "crime and punishment")

    def test_words_in_any_order(self):
        key = bd.normalize("الفقراء فيودور دوستويفسكي")
        self.assertTrue(bd.matches(key, bd.query_tokens("دوستويفسكي الفقراء")))
        self.assertFalse(bd.matches(key, bd.query_tokens("دوستويفسكي الأبله")))


class SameWriterTest(unittest.TestCase):
    """The author point of the buying order: pairs from the real wishlist and catalogue."""

    def same(self, a, b):
        return any(bd.same_writer(x, y) for x in bd.writers(a) for y in bd.writers(b))

    def test_one_person_spelled_two_ways(self):
        for a, b in [
            ("غازي القصيبي", "غازي عبد الرحمن القصيبي"),       # middle names on one side only
            ("أبو الحسن الندوي", "أبو الحسن علي الحسني الندوي"),
            ("كنوت همسون", "كنوت هامسون"),                     # long vowels in the surname
            ("إرنست همينغوي", "إرنست همنغواي"),
            ("ياسوناري كواباتا", "ياسوناري كاواباتا"),
            ("ميشال فوكو", "ميشيل فوكو"),                      # a long vowel swapped in the first name
            ("إرفين يالوم", "إرفين د. يالوم"),                 # initials and titles are dropped
            ("علي الوردي", "د. علي الوردي"),
            ("ميغيل دي ثيربانتس", "ثربانتس"),                  # a one-word name
            ("إبراهيم نصر الله", "إبراهيم نصر الله"),
            ("روجر فيشر، ويليام يوري", "ويليام يوري"),         # one of two authors
            ("قسطنطين جيورجيو", "كونستانتان فيرجيل جورجيو"),   # SAME_WRITERS
        ]:
            with self.subTest(a=a, b=b):
                self.assertTrue(self.same(a, b))

    def test_strangers_who_share_a_surname(self):
        for a, b in [
            ("محمد الأشعري", "محمد متولي الشعراوي"),           # both read شعر without long vowels
            ("محمد حسنين هيكل", "محمد حسين هيكل"),             # the middle names differ
            ("أحمد أمين", "جلال أمين"),
            ("علاء الأسواني", "ابن سينا"),
            ("هان كانغ", "ستيفن كينغ"),
            ("الطيب صالح", "ترجمة: أمين صالح"),                # a translator's credit is not an author
            ("عمر فضل الله", "إبراهيم نصر الله"),
            ("خالد النصر الله", "إبراهيم نصر الله"),
            ("مادلين ميلر", "موليير"),
            ("إي. بي. وايت", "جوزفين تاي"),                   # what is left of a name is too short
            ("محمود شقير", "محمد شقير"),                       # محمود is not محمد
            ("محمد ربيع", "أ.د. محمد شحاته ربيع"),             # DIFFERENT_WRITERS
        ]:
            with self.subTest(a=a, b=b):
                self.assertFalse(self.same(a, b))


def make_workbook(path, catalogue_rows, wishlist_rows, catalogue_header=None, read=None):
    """`read`: indexes of catalogue rows whose Read box is ticked. None leaves the column out."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Catalogue"
    ws.append(list(catalogue_header or bd.CATALOGUE_HEADERS) + ["Search key"] + (["Read"] if read is not None else []))
    for i, row in enumerate(catalogue_rows):
        ws.append(list(row) + ([None, i in read] if read is not None else []))
    wl = wb.create_sheet("Wishlist")
    wl.append(["Spent so far (EGP)", 0, "Estimated total (EGP)", 1000])
    wl.append(["Still to buy", 3])
    wl.append(["Max price = estimated Egyptian retail price (EGP), late 2026."])
    # Column I ("Why recommended") is added when a row has a ninth value, and the store and
    # fair columns J-P when a row has more.
    header = list(bd.WISHLIST_HEADERS) + ([bd.WHY_HEADER] if any(len(r) > 8 for r in wishlist_rows) else [])
    if any(len(r) > 9 for r in wishlist_rows):
        header += ["Neel wa Furat", "Store price (QAR)", "Availability", "Store edition", "Checked",
                   bd.FAIR_STAND_HEADER, bd.FAIR_STOP_HEADER]
    wl.append(header)
    for row in wishlist_rows:
        wl.append(list(row))
    wl.append([None, None, None, None, None, None, False, None])  # an empty checkbox row
    wb.create_sheet("Quick check")
    wb.save(path)


CATALOGUE = [
    # Title, Author, Vol., Publisher, Category, Shelf, Notes
    ("الفقراء", "فيودور دوستويفسكي", None, "عصير الكتب", "رواية مترجمة", "2-1",
     "⚠ Duplicate: another edition on shelf 8-2"),
    ("الفقراء", "دوستويفسكي", None, "دار التنوير", "رواية مترجمة", "8-2", None),
    ("رأيت رام الله", "مريد البرغوثي", None, "دار الشروق", "سيرة", "1-3", "From 2024 عصير الكتب order"),
    ("Pride and Prejudice", "Jane Austen", 1, "Penguin", "English classics", "1-1", None),
    ("كتاب على المكتب", None, None, None, None, "Off-shelf (desk stack)", None),
    ("كتاب لم يصل بعد", "مؤلف", "2, 3, 4", None, "فكر", "Unconfirmed", "ordered, not found yet"),
    ("Untitled notes", None, None, None, None, "1-1", None),
    (1919, "أحمد مراد", None, "دار الشروق", "رواية", "1-3", None),
]
WISHLIST = [
    # Title, Author, Publisher, Priority, Max price, Already own?, Bought, Price paid
    ("رأيت رام الله", "مريد البرغوثي", None, "High", 200, "⚠ Already own", False, None),
    ("الطاعون (كامو)", "ألبير كامو", None, "Medium", 300, "New", False, None),
    ("العطر", "باتريك زوسكيند", None, "Low", 500, "New", True, 420),
]


@unittest.skipIf(openpyxl is None, "openpyxl is not installed")
class BuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.xlsx = Path(self.tmp.name) / "library.xlsx"

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, catalogue=CATALOGUE, wishlist=WISHLIST, config=None, header=None, enrichment=None, read=None):
        make_workbook(self.xlsx, catalogue, wishlist, header, read)
        return bd.build(self.xlsx, config or {"showWishlistPrices": False}, enrichment or {})

    def test_unconfirmed_rows_and_notes_are_left_out(self):
        books, wishlist, _ = self.build()
        self.assertEqual(books["count"], len(CATALOGUE) - 1)
        titles = [b["title"] for b in books["books"]]
        self.assertNotIn("كتاب لم يصل بعد", titles)
        text = json.dumps([books, wishlist], ensure_ascii=False)
        for note in ("Duplicate", "عصير الكتب order", "ordered, not found"):
            self.assertNotIn(note, text)
        self.assertNotIn("420", text)  # price paid
        for b in books["books"]:
            self.assertLessEqual(set(b), bd.BOOK_FIELDS)

    def test_shelf_order_and_codes(self):
        books, _, _ = self.build()
        shelves = [b["shelf"] for b in books["books"]]
        self.assertEqual(shelves, ["1-1", "1-1", "1-3", "1-3", "2-1", "8-2", "desk"])
        self.assertEqual(books["books"][0]["title"], "Pride and Prejudice")  # Sheet row order within 1-1

    def test_number_of_copies_is_not_published(self):
        books, _, _ = self.build()
        poor = [b for b in books["books"] if b["title"] == "الفقراء"]
        self.assertEqual(len(poor), 2)  # both copies are listed, each where it sits
        self.assertTrue(all("copies" not in b for b in books["books"]))
        self.assertNotIn("copies", bd.BOOK_FIELDS)  # so the audit rejects the field

    def test_fields_language_and_numbers(self):
        books, _, _ = self.build()
        by_title = {b["title"]: b for b in books["books"]}
        self.assertIn("1919", by_title)  # a numeric title becomes text, not 1919.0
        self.assertEqual(by_title["Pride and Prejudice"]["vol"], "1")
        self.assertEqual(by_title["Pride and Prejudice"]["lang"], "en")
        self.assertEqual(by_title["Untitled notes"]["lang"], "en")  # uncategorised Latin title
        self.assertEqual(by_title["رأيت رام الله"]["lang"], "ar")
        self.assertEqual(by_title["رأيت رام الله"]["key"], bd.normalize("رأيت رام الله مريد البرغوثي"))
        ids = [b["id"] for b in books["books"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_wishlist(self):
        _, wishlist, report = self.build()
        items = {i["title"]: i for i in wishlist["items"]}
        self.assertEqual(len(items), 3)
        self.assertTrue(items["رأيت رام الله"].get("owned"))
        self.assertNotIn("owned", items["الطاعون (كامو)"])
        self.assertTrue(items["العطر"].get("bought"))
        self.assertEqual(items["العطر"]["priority"], "low")
        self.assertTrue(all("price" not in i for i in wishlist["items"]))
        self.assertFalse(any("the Sheet says" in line for line in report.lines))

    def test_wishlist_prices_only_when_turned_on(self):
        _, wishlist, _ = self.build(config={"showWishlistPrices": True})
        self.assertEqual([i.get("price") for i in wishlist["items"]], [200, 300, 500])

    def test_brackets_and_authors_in_the_owned_check(self):
        catalogue = CATALOGUE + [
            ("الطاعون", "ألبير كامو", None, None, "رواية مترجمة", "2-1", None),
            ("عطر الياسمين", "كاتب آخر", None, None, "رواية", "2-1", None),
        ]
        _, wishlist, _ = self.build(catalogue=catalogue)
        items = {i["title"]: i for i in wishlist["items"]}
        self.assertTrue(items["الطاعون (كامو)"].get("owned"))
        self.assertNotIn("owned", items["العطر"])  # a different book that shares a word

    def test_owned_check_forgives_transliteration(self):
        catalogue = CATALOGUE + [
            ("الساعة الخامسة والعشرون", "كونستانتان فيرجيل جورجيو", None, None, "رواية مترجمة", "Unconfirmed", None),
        ]
        wishlist = [("الساعة الخامسة والعشرون", "قسطنطين جيورجيو", None, "Medium", 500, "⚠ Already own", False, None)]
        _, wish, report = self.build(catalogue=catalogue, wishlist=wishlist)
        self.assertTrue(wish["items"][0].get("owned"))
        self.assertFalse(any("the Sheet says" in line for line in report.lines))

    def test_renamed_header_stops_the_build(self):
        header = list(bd.CATALOGUE_HEADERS)
        header[2] = "Volume"
        with self.assertRaises(bd.BuildError) as ctx:
            self.build(header=header)
        self.assertIn("column C", ctx.exception.problems[0])

    def test_bad_shelf_codes_stop_the_build(self):
        for code in ("10-1", "3-8", "6-2", "3_5", ""):
            with self.subTest(code=code), self.assertRaises(bd.BuildError):
                self.build(catalogue=CATALOGUE + [("كتاب", None, None, None, None, code, None)])

    def test_audit_catches_leaks(self):
        books = {"count": 1, "books": [{"id": "x", "title": "t", "notes": "secret", "shelf": "1-1"}]}
        wishlist = {"count": 1, "items": [{"id": "y", "title": "w", "priority": "high", "price": 5}]}
        problems = bd.audit(books, wishlist, {"showWishlistPrices": False})
        self.assertEqual(len(problems), 2)

    def test_audit_checks_the_extra_details(self):
        books = {"count": 1, "books": [{"id": "x", "title": "t", "shelf": "1-1", "read": True, "price": 90,
                                        "cover": "https://example.com/cover.jpg"}]}
        problems = bd.audit(books, {"items": []}, {})
        self.assertEqual(len(problems), 4, problems)  # cover host, price switched off, no currency, read
        books["books"][0].update(cover=bd.OL_COVER.format(7), currency="QAR", store="https://evil.example/x")
        self.assertEqual(len(bd.audit(books, {"items": []}, {"showRetailPrices": True, "showReadStatus": True})), 1)
        # the store's book page fails without the section parameter
        books["books"][0].update(store=bd.NWF_ITEM + "lbb1-2", cover="https://www.neelwafurat.com/images/lb/1.jpg")
        self.assertEqual(len(bd.audit(books, {"items": []}, {"showRetailPrices": True, "showReadStatus": True})), 1)
        self.assertEqual(bd.nwf_link("lbb1-2"), "https://www.neelwafurat.com/itempage.aspx?id=lbb1-2&search=books")
        books["books"][0].update(store=bd.nwf_link("lbb1-2"))
        self.assertEqual(bd.audit(books, {"items": []}, {"showRetailPrices": True, "showReadStatus": True}), [])

    def test_wikipedia_excerpt_follows_the_work(self):
        work = bd.lookup_key("الفقراء", "فيودور دوستويفسكي")
        enrichment = {"wikipedia": {work: {
            "qid": "Q1", "title": "الفقراء", "authors": ["فيودور دوستويفسكي"], "lang": "ar", "page": "الفقراء (رواية)",
            "url": "https://ar.wikipedia.org/wiki/%D8%A7", "text": "الفقراء هي أولى روايات دوستويفسكي."}}}
        books, _, _ = self.build(enrichment=enrichment)
        poor = [b for b in books["books"] if b["title"] == "الفقراء"]
        self.assertEqual(len(poor), 2)
        for b in poor:  # both copies: the excerpt describes the work
            self.assertEqual(b["about"], {"text": "الفقراء هي أولى روايات دوستويفسكي.", "lang": "ar",
                                          "url": "https://ar.wikipedia.org/wiki/%D8%A7", "title": "الفقراء (رواية)"})
        self.assertEqual(sum("about" in b for b in books["books"]), 2)

    def test_audit_takes_descriptions_from_wikipedia_only(self):
        about = {"text": "نبذة.", "url": "https://ar.wikipedia.org/wiki/X", "title": "X", "lang": "ar"}
        books = {"count": 1, "books": [{"id": "x", "title": "t", "about": about}]}
        self.assertEqual(bd.audit(books, {"items": []}, {}), [])
        for bad in ({**about, "url": "https://www.neelwafurat.com/itempage.aspx?id=1"},
                    {**about, "text": "ن" * 600}, {**about, "blurb": "x"}, "text"):
            books["books"][0]["about"] = bad
            self.assertEqual(len(bd.audit(books, {"items": []}, {})), 1, bad)

    def test_a_note_quoted_by_a_wikipedia_excerpt_is_not_a_leak(self):
        note = "الملهاة الفلسطينية"
        rows = [bd.Book(7, "زمن الخيول البيضاء", "إبراهيم نصر الله", "", "", "رواية", "1-7", note)]
        about = {"text": f"رواية من سلسلة {note}.", "url": "https://ar.wikipedia.org/wiki/X", "title": "X",
                 "lang": "ar"}
        books = {"count": 1, "books": [{"id": "x", "title": "زمن الخيول البيضاء", "about": about}]}
        self.assertEqual(bd.audit(books, {"items": []}, {}, rows), [])
        books["books"][0]["category"] = note  # anywhere else, it is
        self.assertEqual(len(bd.audit(books, {"items": []}, {}, rows)), 1)

    def test_publishers_compare_by_their_distinctive_words(self):
        self.assertTrue(bd.same_publisher("دار التنوير", "دار التنوير للطباعة والنشر"))
        self.assertTrue(bd.same_publisher("عصير الكتب", "دار عصير الكتب للنشر والتوزيع"))
        self.assertTrue(bd.same_publisher("Penguin", "Penguin Books Ltd"))
        self.assertFalse(bd.same_publisher("دار التنوير", "دار الشروق"))
        self.assertFalse(bd.same_publisher("", "دار الشروق"))
        self.assertEqual(bd.edition_key("الفقراء", "دوستويفسكي", "دار التنوير"),
                         bd.edition_key("الفقراء", "فيودور دوستويفسكي", "التنوير للطباعة والنشر"))

    def test_store_details_need_the_same_edition(self):
        tanweer = bd.edition_key("الفقراء", "دوستويفسكي", "دار التنوير")
        asir = bd.edition_key("الفقراء", "فيودور دوستويفسكي", "عصير الكتب")
        enrichment = {"neelwafurat": {
            tanweer: {"id": "lbb1-2", "edition": True, "isbn": "9789776483835", "pages": 216,
                      "price": 24.75, "currency": "QAR", "cover": "https://www.neelwafurat.com/images/lb/1.jpg"},
            asir: {"id": "egb3-4", "edition": False, "price": 29.0, "currency": "QAR",
                   "cover": "https://www.neelwafurat.com/images/eg/3.jpg"},
        }}
        books, _, _ = self.build(enrichment=enrichment, config={"showRetailPrices": True})
        first, second = [b for b in books["books"] if b["title"] == "الفقراء"]
        self.assertEqual(second["publisher"], "دار التنوير")
        self.assertEqual((second["isbn"], second["pages"], second["price"], second["currency"]),
                         ("9789776483835", 216, 24.75, "QAR"))
        self.assertEqual(second["store"], bd.nwf_link("lbb1-2"))
        # Another publisher's edition: a link and a cover, but no ISBN, pages or price.
        self.assertEqual(first["store"], bd.nwf_link("egb3-4"))
        self.assertEqual(first["cover"], "https://www.neelwafurat.com/images/eg/3.jpg")
        self.assertFalse({"isbn", "pages", "price"} & set(first))
        books, _, _ = self.build(enrichment=enrichment)
        self.assertFalse(any("price" in b for b in books["books"]))  # prices need showRetailPrices

    def test_open_library_gives_the_isbn_of_the_same_edition_only(self):
        penguin = bd.edition_key("Pride and Prejudice", "Jane Austen", "Penguin")
        enrichment = {"oleditions": {penguin: {"isbn": "9780141439518", "cover": 123, "publisher": "Penguin Books"}}}
        books, _, _ = self.build(enrichment=enrichment)
        book = next(b for b in books["books"] if b["title"] == "Pride and Prejudice")
        self.assertEqual(book["isbn"], "9780141439518")
        self.assertEqual(book["cover"], bd.OL_COVER.format(123))

    def test_wishlist_publisher_cover_and_store_price(self):
        wishlist = [("الطاعون (كامو)", "ألبير كامو", "دار الآداب", "Medium", 300, "New", False, None),
                    ("العطر", "باتريك زوسكيند", None, "Low", 500, "New", False, None)]
        plague = bd.edition_key("الطاعون (كامو)", "ألبير كامو", "دار الآداب")
        perfume = bd.edition_key("العطر", "باتريك زوسكيند", "")
        enrichment = {"neelwafurat": {
            plague: {"id": "lbb1-2", "edition": True, "price": 40.0, "currency": "QAR", "checked": "2026-12-15",
                     "cover": "https://www.neelwafurat.com/images/lb/1.jpg"},
            perfume: {"id": "egb3-4", "edition": False, "price": 29.0, "currency": "QAR",
                      "otherCover": "https://www.neelwafurat.com/images/eg/3.jpg"},
        }}
        _, doc, _ = self.build(wishlist=wishlist, enrichment=enrichment, config={"showWishlistPrices": True})
        plague_item, perfume_item = doc["items"]
        self.assertEqual(plague_item["publisher"], "دار الآداب")
        self.assertEqual(plague_item["storePrice"], {"amount": 40.0, "currency": "QAR", "checked": "2026-12-15"})
        self.assertEqual(plague_item["store"], bd.nwf_link("lbb1-2"))
        # Another edition: a link and a cover, but not its price.
        self.assertEqual(perfume_item["cover"], "https://www.neelwafurat.com/images/eg/3.jpg")
        self.assertNotIn("storePrice", perfume_item)
        _, doc, _ = self.build(wishlist=wishlist, enrichment=enrichment)
        self.assertFalse(any("storePrice" in i or "price" in i for i in doc["items"]))
        doc["items"][0]["storePrice"] = {"amount": 1, "currency": "QAR", "paid": 2}
        self.assertTrue(bd.audit({"books": []}, doc, {"showWishlistPrices": True}))

    def test_wishlist_sold_out_tag(self):
        wishlist = [("بيدرو بارامو", "خوان رولفو", "دار المدى", "High", 200, "New", False, None),
                    ("العادات الذرية", "جيمس كلير", "دار التنوير", "High", 600, "New", False, None),
                    ("فردقان", "يوسف زيدان", "دار الشروق", "Low", 150, "New", False, None),
                    ("وحي", "حبيب عبد الرب سروري", "دار الساقي", "Low", 150, "New", False, None)]
        key = lambda w: bd.edition_key(w[0], w[1], w[2])
        enrichment = {
            "neelwafurat": {
                key(wishlist[0]): {"id": "lbb1-1", "edition": True, "availability": "نافد", "checked": "2026-12-19",
                                   "price": 30.0, "currency": "QAR"},
                key(wishlist[1]): {"id": "lbb2-2", "edition": True, "availability": "نافد", "price": 40.0, "currency": "QAR",
                                   "inStockElsewhere": {"id": "lbb3-3", "publisher": "منشورات الرمل", "price": 36.4, "currency": "QAR"}},
                key(wishlist[2]): {"id": "egb4-4", "edition": True, "availability": "يتوفر في 48 ساعة"},
            },
            # found by hand under another title (enrich.py cannot keep these)
            "neelwafurat-manual": {key(wishlist[3]): {"id": "lbb5-5", "edition": True, "availability": "", "checked": "2026-12-19"}},
        }
        _, doc, _ = self.build(wishlist=wishlist, enrichment=enrichment, config={"showWishlistPrices": True})
        pedro, habits, fardaqan, wahy = doc["items"]
        self.assertEqual(pedro["availability"], {"status": "soldOut", "checked": "2026-12-19"})
        self.assertEqual(pedro["store"], bd.nwf_link("lbb1-1"))
        # The wished edition is sold out, another is in stock: link to it, without its price or a tag.
        self.assertEqual(habits["store"], bd.nwf_link("lbb3-3"))
        self.assertNotIn("availability", habits)
        self.assertNotIn("storePrice", habits)
        self.assertNotIn("availability", fardaqan)  # it can come within 48 hours
        self.assertEqual(wahy["store"], bd.nwf_link("lbb5-5"))
        self.assertEqual([bd.store_status(a) for a in ("", "نافد", "تحت الطبع", "ملغى", "غير متوفر حالياً")],
                         [None, "soldOut", "reprinting", "withdrawn", "soldOut"])
        self.assertFalse(bd.audit({"books": []}, doc, {"showWishlistPrices": True}))
        doc["items"][0]["availability"] = {"status": "نافد (بإمكانك إضافته)"}
        self.assertTrue(bd.audit({"books": []}, doc, {"showWishlistPrices": True}))

    def test_fair_stand_and_stop(self):
        store = (None,) * 5  # columns J-N, which the build ignores
        row = lambda title, stand, stop, bought=False: (title, "مؤلف", None, "High", 100, "New", bought, None, None,
                                                        *store, stand, stop)
        wishlist = [
            row("أ", "L3 · Hall 3", 77),
            row("ب", "B6 · Hall 1 · other edition: الدار المصرية اللبنانية", 4.0),
            row("ج", "S30 · Hall 6 · ask first", "89"),
            row("د", "Not at the fair", None),
            row("هـ", "Already own", None),
            row("و", None, None),
            row("ز", "somewhere in hall 2", 3),
            row("ح", "E6 · Hall 2", None),
            row("ط", "K5 · Hall 3", 77, bought=True),  # stop 77 is L3 in row 1
        ]
        _, doc, report = self.build(wishlist=wishlist)
        fair = {i["title"]: i.get("fair") for i in doc["items"]}
        self.assertEqual(fair["أ"], {"stop": 77, "stand": "L3", "hall": 3})
        self.assertEqual(fair["ب"], {"stop": 4, "stand": "B6", "hall": 1, "edition": "الدار المصرية اللبنانية"})
        self.assertEqual(fair["ج"], {"stop": 89, "stand": "S30", "hall": 6, "ask": True})
        self.assertEqual(fair["د"], {"absent": True})
        for title in ("هـ", "و", "ز", "ح"):
            self.assertIsNone(fair[title], title)
        warnings = "\n".join(report.warnings)
        self.assertIn("'somewhere in hall 2' is not a stand", warnings)
        self.assertIn("stand E6 has no stop number", warnings)
        self.assertIn("fair stop 77 is stand L3 in another row, not K5", warnings)
        self.assertFalse(bd.audit({"books": []}, doc, {"showWishlistPrices": False}))

        doc["items"][0]["fair"] = {**fair["أ"], "note": "x"}
        self.assertTrue(bd.audit({"books": []}, doc, {"showWishlistPrices": False}))
        doc["items"][0]["fair"] = {"stop": "77", "stand": "L3", "hall": 3}
        self.assertTrue(bd.audit({"books": []}, doc, {"showWishlistPrices": False}))

        fair_map = {"stands": {"L3": {"hall": 3}, "B6": {"hall": 1}, "S30": {"hall": 6}}}
        items = [{"title": "أ", "fair": {"stop": 1, "stand": "L3", "hall": 3}},
                 {"title": "ب", "fair": {"stop": 2, "stand": "L3", "hall": 2}},
                 {"title": "ج", "fair": {"stop": 3, "stand": "Z9", "hall": 3}},
                 {"title": "د", "fair": {"absent": True}}]
        self.assertEqual(len(bd.check_fair_stands(items, fair_map)), 2)

    def test_the_fair_map_has_every_route_stand(self):
        fair_map = json.loads((ROOT / "site" / "data" / "fair.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(h["hall"] for h in fair_map["halls"]), [1, 2, 3, 4, 5, 6])
        for hall in fair_map["halls"]:
            self.assertTrue((ROOT / "site" / hall["image"]).exists(), hall["image"])
        wishlist = json.loads((ROOT / "site" / "data" / "wishlist.json").read_text(encoding="utf-8"))
        self.assertEqual(bd.check_fair_stands(wishlist["items"], fair_map), [])
        for code, stand in fair_map["stands"].items():
            self.assertRegex(code, bd.FAIR_CODE)
            self.assertEqual(len(stand["rect"]), 4)

    def test_wishlist_score_order_evidence_and_publisher_remarks(self):
        wishlist = [
            # Low priority but strong evidence: still after every High book.
            ("الشيخ والبحر", "إرنست همينغوي", "إبهار", "Low", 300, "New", False, None,
             "Bokklubben World Library (100 authors' choice); BBC Big Read; Pulitzer Prize (fiction) winner; "
             "Open Library readers 3.9/5 (248 ratings)"),
            ("موت صغير", "محمد حسن علوان", "دار الساقي", "High", 1000, "New", False, None, "Arabic Booker 2017 winner"),
            ("الجرس الزجاجي", "سيلفيا بلاث", "Ordered 2024 (عصير الكتب) — not on your shelves", "High", 650,
             "New", False, None, "Open Library readers 4.1/5 (83 ratings)"),
            ("الحفيدة الأميركية", "إنعام كجه جي", None, "High", 649, "New", False, None, None),
            ("العطر", "باتريك زوسكيند", None, "Medium", 500, "New", True, 420, "Something new; BBC Big Read"),
            ("ما وراء الخير والشر", "فريدريك نيتشه", None, "Medium", 450, "New", False, None,
             "Open Library readers 4.0/5 (1 ratings)"),
        ]
        catalogue = CATALOGUE + [("هكذا تكلم زرادشت", "فريدريك نيتشه", None, None, "فلسفة", "1-2", None)]
        wiki = {bd.lookup_key("موت صغير", "محمد حسن علوان"): {
            "text": "رواية لمحمد حسن علوان.", "url": "https://ar.wikipedia.org/wiki/x", "page": "موت صغير", "lang": "ar"}}
        _, doc, report = self.build(catalogue=catalogue, wishlist=wishlist, enrichment={"wikipedia": wiki})
        sea, death, bell, granddaughter, perfume, nietzsche = doc["items"]
        self.assertEqual(sea["evidence"], [{"src": "worldLibrary", "result": "listed"}, {"src": "bigRead", "result": "listed"},
                                           {"src": "pulitzerFiction", "result": "winner"}])
        self.assertEqual(sea["readers"], {"avg": 3.9, "count": 248})
        self.assertEqual(sea["points"]["prizes"], 6)  # 2.5 + 1.5 + 2.5, capped at 6
        self.assertEqual(death["evidence"], [{"src": "ipaf", "result": "winner", "year": 2017}])
        self.assertEqual(death["score"], 3.0)
        self.assertEqual(death["about"]["text"], "رواية لمحمد حسن علوان.")
        # A remark about an order is not a publisher.
        self.assertNotIn("publisher", bell)
        self.assertNotIn("Ordered", json.dumps(doc, ensure_ascii=False))
        # No evidence at all: score 0, still ordered by priority.
        self.assertEqual((granddaughter["score"], granddaughter.get("evidence")), (0.0, None))
        # Too few ratings count for nothing; an author already in the library adds a point.
        self.assertEqual(nietzsche["points"], {"prizes": 0, "readers": 0, "fit": 1.0, "popularity": 0.0})
        self.assertNotIn("readers", nietzsche)
        # Order: High by score (death 3.0 > bell 2.2 from readers > granddaughter 0), then Medium,
        # then Low. Bought books get no number.
        self.assertEqual(bell["score"], 2.2)
        self.assertEqual([death["order"], bell["order"], granddaughter["order"], nietzsche["order"], sea["order"]],
                         [1, 2, 3, 4, 5])
        self.assertNotIn("order", perfume)
        self.assertTrue(any("Something new" in w for w in report.warnings))
        doc["items"][0]["evidence"].append({"src": "x", "note": "y"})
        self.assertTrue(bd.audit({"books": []}, doc, {}))

    def test_popularity_rank_at_neel_wa_furat(self):
        wishlist = [
            ("موت صغير", "محمد حسن علوان", "دار الساقي", "High", 1000, "New", False, None, "Arabic Booker 2017 winner"),
            ("الحفيدة الأميركية", "إنعام كجه جي", "دار الجديد", "High", 649, "New", False, None, None),
            ("ما وراء الخير والشر", "فريدريك نيتشه", None, "Medium", 450, "New", False, None, None),
        ]
        store = {
            bd.edition_key("موت صغير", "محمد حسن علوان", "دار الساقي"):
                {"id": "lbb1-1", "edition": True, "rank": 812, "isbn": "9786144259276", "pages": 592, "checked": "2026-12-20"},
            bd.edition_key("الحفيدة الأميركية", "إنعام كجه جي", "دار الجديد"):
                {"id": "lbb2-2", "edition": False, "rank": 4500, "isbn": "9786144259276", "pages": 200},
            bd.edition_key("ما وراء الخير والشر", "فريدريك نيتشه", ""): {"id": "lbb3-3", "rank": 250000},
        }
        _, doc, _ = self.build(wishlist=wishlist, enrichment={"neelwafurat": store})
        death, granddaughter, beyond = doc["items"]
        self.assertEqual((death["points"]["popularity"], death["score"]), (1.5, 4.5))
        self.assertEqual(death["popular"], {"rank": 812, "checked": "2026-12-20"})
        self.assertEqual((granddaughter["points"]["popularity"], granddaughter["popular"]["rank"]), (1.0, 4500))
        self.assertNotIn("popular", beyond)  # past 20,000 it earns nothing and is not shown
        self.assertEqual(beyond["points"]["popularity"], 0.0)
        # The wished edition's ISBN and pages are published; another edition's are not.
        self.assertEqual((death["isbn"], death["pages"]), ("9786144259276", 592))
        self.assertNotIn("isbn", granddaughter)
        self.assertEqual(bd.audit({"books": []}, doc, {"showWishlistPrices": False}), [])
        doc["items"][0]["popular"]["note"] = "x"
        self.assertTrue(bd.audit({"books": []}, doc, {"showWishlistPrices": False}))
        self.assertEqual([bd.popularity_points(r) for r in (None, 1, 1000, 1001, 5000, 20000, 20001)],
                         [0.0, 1.5, 1.5, 1.0, 1.0, 0.5, 0.0])

    def test_weight_estimate(self):
        # A 300-page 21×14 softcover: 29 g of cover and 36 g per page per m² of page.
        self.assertEqual(bd.estimate_grams(300, "21×14", "ورقي غلاف عادي"), 350)
        self.assertEqual(bd.estimate_grams(300, "21×14", "ورقي غلاف كرتوني"), 430)  # boards add about 90 g
        self.assertEqual(bd.estimate_grams(300, ""), 350)  # size unknown: 21×14
        self.assertEqual(bd.estimate_grams(300, "24×17"), 410)  # the store's catch-all size
        self.assertEqual(bd.estimate_grams(300, "17×24"), 470)  # a real 17×24
        self.assertEqual(bd.estimate_grams(600, "21×14", "", 2), 690)  # a set: a cover per volume
        self.assertEqual(bd.page_area("3×4"), bd.WEIGHT_DEFAULT_AREA)  # not a book's size

        wishlist = [
            ("موت صغير", "محمد حسن علوان", "دار الساقي", "High", 1000, "New", False, None, None),
            ("الحفيدة الأميركية", "إنعام كجه جي", "دار الجديد", "High", 649, "New", False, None, None),
            ("ما وراء الخير والشر", "فريدريك نيتشه", None, "Medium", 450, "New", False, None, None),
            ("كتاب بلا صفحات", "مؤلف ما", None, "Low", 100, "New", False, None, None),
        ]
        specs = {
            bd.edition_key("موت صغير", "محمد حسن علوان", "دار الساقي"):
                {"id": "lbb1-1", "pages": 592, "size": "21×14", "binding": "ورقي غلاف عادي", "volumes": 1, "basis": "edition"},
            bd.edition_key("الحفيدة الأميركية", "إنعام كجه جي", "دار الجديد"):
                {"id": "lbb2-2", "pages": 200, "size": "20×14", "binding": "ورقي غلاف عادي", "volumes": 1, "basis": "otherEdition"},
            bd.edition_key("ما وراء الخير والشر", "فريدريك نيتشه", ""):
                {"id": "lbb3-3", "pages": 300, "size": "24×17", "binding": "ورقي غلاف فني", "volumes": 1, "basis": "edition"},
        }
        _, doc, report = self.build(wishlist=wishlist, enrichment={"specs": specs})
        death, granddaughter, beyond, unknown = doc["items"]
        self.assertEqual(death["weight"], {"grams": 660, "basis": "edition"})
        self.assertEqual(granddaughter["weight"], {"grams": 230, "basis": "otherEdition"})
        self.assertEqual(beyond["weight"], {"grams": 520, "basis": "edition"})  # «غلاف فني» is a hard cover
        # No page count anywhere: the middle of the others' weights, marked as such.
        self.assertEqual(unknown["weight"], {"grams": 520, "basis": "typical"})
        self.assertIn("1 at a typical 520 g", "\n".join(report.lines))
        self.assertEqual(bd.audit({"books": []}, doc, {"showWishlistPrices": True}), [])
        for bad in ({"grams": 520.5, "basis": "edition"}, {"grams": 520, "basis": "guess"},
                    {"grams": 520, "basis": "edition", "note": "x"}):
            death["weight"] = bad
            self.assertTrue(bd.audit({"books": []}, doc, {"showWishlistPrices": True}), bad)

    def test_a_store_entry_found_by_hand_comes_first(self):
        wish = bd.Wish(5, "بقايا اليوم", "كازو إيشيغورو", "High", None, False, None, "")
        key = bd.edition_key(wish.title, wish.author, wish.publisher)
        enrichment = {"neelwafurat": {key: {"id": "lbb9-9", "rank": 300, "checked": "2026-12-21"}},
                      "neelwafurat-manual": {key: {"id": "lbb7-7", "edition": False}}}
        entry = bd.store_entry(wish, enrichment)
        self.assertEqual((entry["id"], entry["rank"], entry["rankChecked"]), ("lbb7-7", 300, "2026-12-21"))

    def test_volumes_under_one_title_get_no_edition_details(self):
        def book(row, title, vol, author="فيودور دوستويفسكي"):
            return bd.Book(row, title, author, vol, "المركز الثقافي العربي", "رواية مترجمة", "1-1", "")

        crime = [book(2, "الجريمة والعقاب", "1"), book(3, "الجريمة والعقاب", "2")]
        mishima = [book(4, "ثلج الربيع", "1", "يوكيو ميشيما"), book(5, "الجياد الهاربة", "2", "يوكيو ميشيما")]
        split = bd.split_volumes(crime + mishima)
        self.assertEqual(split, {bd.lookup_key("الجريمة والعقاب", "دوستويفسكي")})

        cover = "https://www.neelwafurat.com/images/lb/9.jpg"
        listing = {"id": "lbb9-9", "edition": True, "isbn": "9789774212680", "pages": 886,
                   "price": 69.62, "currency": "QAR", "cover": cover}
        enrichment = {
            "neelwafurat": {bd.edition_key(b.title, b.author, b.publisher): listing for b in crime + mishima},
            "openlibrary": {bd.lookup_key("الجريمة والعقاب", "دوستويفسكي"): {"pages": 500, "rating": 4.2, "ratings": 9}},
        }
        config = {**bd.DEFAULT_CONFIG, "showRetailPrices": True}
        details = bd.extra_details(crime[0], enrichment, config, split)
        self.assertEqual(details, {"cover": cover, "store": bd.nwf_link("lbb9-9"), "rating": 4.2, "ratings": 9})
        # A volume of a series with its own title is its own book.
        details = bd.extra_details(mishima[0], enrichment, config, split)
        self.assertEqual((details["isbn"], details["pages"], details["price"]), ("9789774212680", 886, 69.62))

    def test_read_column_is_optional_and_published_only_when_turned_on(self):
        books, _, _ = self.build()  # no Read column at all
        self.assertFalse(any("read" in b for b in books["books"]))
        books, _, _ = self.build(read={2})
        self.assertFalse(any("read" in b for b in books["books"]))
        books, _, _ = self.build(read={2, 5}, config={"showReadStatus": True})
        self.assertEqual([b["title"] for b in books["books"] if b.get("read")], ["رأيت رام الله"])

    def test_extra_details_follow_the_work(self):
        poor = bd.lookup_key("الفقراء", "فيودور دوستويفسكي")
        self.assertEqual(poor, bd.lookup_key("الفقراء (طبعة جديدة)", "دوستويفسكي"))
        enrichment = {"openlibrary": {
            poor: {"pages": 180, "cover": 42, "rating": 4.126, "ratings": 7},
            bd.lookup_key("1919", "أحمد مراد"): {"pages": 300, "rating": 5.0, "ratings": 1},
        }}
        books, _, report = self.build(enrichment=enrichment, config={"minRatings": 5})
        by_title = {}
        for b in books["books"]:
            by_title.setdefault(b["title"], []).append(b)
        for copy in by_title["الفقراء"]:
            self.assertEqual((copy["pages"], copy["rating"], copy["ratings"]), (180, 4.13, 7))
            self.assertEqual(copy["cover"], "https://covers.openlibrary.org/b/id/42-M.jpg")
        self.assertEqual(by_title["1919"][0]["pages"], 300)
        self.assertNotIn("rating", by_title["1919"][0])  # one vote is below minRatings
        self.assertFalse(any("pages" in b for b in by_title["رأيت رام الله"]))

    def test_read_enrichment_keeps_matches_only(self):
        folder = Path(self.tmp.name) / "enrichment"
        folder.mkdir()
        (folder / "openlibrary.json").write_text(json.dumps([
            {"key": "a|b", "title": "A", "match": {"pages": 10}},
            {"key": "c|d", "title": "C", "match": None},
        ]), encoding="utf-8")
        self.assertEqual(bd.read_enrichment(folder), {"openlibrary": {"a|b": {"pages": 10}}})
        self.assertEqual(bd.read_enrichment(folder / "missing"), {})


class EvidenceTest(unittest.TestCase):
    """Column I wordings: Booker and International Booker with or without a year, longlists,
    and the Wikipedia count used for older classics."""

    def parse(self, why):
        report = bd.Report()
        items, readers, points = bd.parse_evidence(why, "test", report)
        self.assertEqual(report.warnings, [])
        return items, points

    def test_booker_with_and_without_year(self):
        self.assertEqual(self.parse("Booker Prize winner"), ([{"src": "booker", "result": "winner"}], 2.5))
        self.assertEqual(self.parse("Booker Prize 1987 winner"),
                         ([{"src": "booker", "result": "winner", "year": 1987}], 2.5))
        self.assertEqual(self.parse("International Booker Prize 2021 longlist"),
                         ([{"src": "intlBooker", "result": "longlist", "year": 2021}], 0.6))
        self.assertEqual(self.parse("Booker Prize 2003 longlist")[1], 0.6)

    def test_wikipedia_languages(self):
        items, points = self.parse("Wikipedia articles in 25 languages")
        self.assertEqual(items, [{"src": "wikiLangs", "result": "listed", "langs": 25}])
        self.assertEqual(points, 2.0)
        self.assertEqual(self.parse("Wikipedia articles in 10 languages")[1], 1.5)
        self.assertEqual(self.parse("Wikipedia articles in 7 languages")[1], 1.0)
        self.assertEqual(self.parse("Wikipedia articles on the poet in 13 languages"),
                         ([{"src": "wikiLangsPoet", "result": "listed", "langs": 13}], 1.5))

    def test_unknown_wording_warns(self):
        report = bd.Report()
        self.assertEqual(bd.parse_evidence("Booker Prize longlisted", "row 9", report)[2], 0)
        self.assertEqual(len(report.warnings), 1)


class PublishedDataTest(unittest.TestCase):
    """Checks the committed site/data/*.json, which is what GitHub publishes."""

    def setUp(self):
        books = ROOT / "site" / "data" / "books.json"
        wishlist = ROOT / "site" / "data" / "wishlist.json"
        if not books.exists():
            self.skipTest("site/data/books.json has not been built yet")
        self.books = json.loads(books.read_text(encoding="utf-8"))
        self.wishlist = json.loads(wishlist.read_text(encoding="utf-8"))
        self.config = json.loads((ROOT / "site" / "config.json").read_text(encoding="utf-8"))

    def test_privacy_audit(self):
        self.assertEqual(bd.audit(self.books, self.wishlist, self.config), [])
        self.assertEqual(self.books["count"], len(self.books["books"]))
        self.assertNotIn("unconfirmed", {b.get("shelf") for b in self.books["books"]})

    def test_keys_match_the_normalization(self):
        for b in self.books["books"]:
            self.assertEqual(b["key"], bd.normalize(f"{b['title']} {b.get('author', '')}"))

    def search(self, query):
        tokens = bd.query_tokens(query)
        return [b for b in self.books["books"] if bd.matches(b["key"], tokens)]

    def test_search_finds_dostoevsky(self):
        found = self.search("دوستويفسكي")
        self.assertGreater(len(found), 0)
        self.assertTrue(all("دوستويفسكي" in b.get("author", "") + b["title"] for b in found))

    def test_search_forgives_spelling(self):
        for written, typed in (("الساعة الخامسة والعشرون", "ساعه خامسه وعشرون"),
                               ("أحلام مستغانمي", "احلام مستغانمي")):
            with self.subTest(written=written):
                self.assertEqual(
                    [b["id"] for b in self.search(written)], [b["id"] for b in self.search(typed)]
                )


if __name__ == "__main__":
    unittest.main()


class ServedFilesTest(unittest.TestCase):
    def test_the_owners_name_is_in_no_file_the_site_serves(self):
        # CLAUDE.md, "Privacy defaults". The build's audit reads only the JSON; comments count too.
        site = Path(bd.__file__).resolve().parent.parent / "site"
        for path in site.rglob("*"):
            if path.suffix in {".js", ".css", ".html", ".json", ".webmanifest"}:
                self.assertNotIn("nasser", path.read_text(encoding="utf-8").lower().replace("abdel nasser", ""), path.name)


class AseeralkotbTest(unittest.TestCase):
    def test_isbn_check_digit_and_sets(self):
        import aseeralkotb as asr
        self.assertTrue(asr.valid_isbn("9789953688978"))
        self.assertFalse(asr.valid_isbn("9789953688979"))
        self.assertTrue(asr.valid_isbn("0306406152"))
        self.assertTrue(asr.is_set("وحي القلم", "وحي القلم ( 3 أجزاء)"))
        self.assertFalse(asr.is_set("وحي القلم", "وحي القلم"))
        self.assertFalse(asr.is_set("آنا كارنينا (جزءان)", "آنا كارنينا (جزءان)"))


class SheetIsbnTest(unittest.TestCase):
    def test_sheet_isbn_is_checked_and_wins(self):
        report = bd.Report()
        self.assertEqual(bd.sheet_isbn(9789933583484.0, "row 7", report), "9789933583484")
        self.assertEqual(bd.sheet_isbn("978-9933-58348-4", "row 7", report), "9789933583484")
        self.assertEqual(bd.sheet_isbn(306406152, "row 8", report), "0306406152")  # leading zero put back
        self.assertEqual(report.warnings, [])
        self.assertEqual(bd.sheet_isbn(9789933583485, "row 9", report), "")
        self.assertEqual(len(report.warnings), 1)
        book = bd.Book(7, "ألف عالم وعالم", "يوهان كريستوف بُرغل", "", "دار الوراق", "أدب", "2-1", "",
                       isbn="9789933583484")
        key = bd.edition_key(book.title, book.author, book.publisher)
        enrichment = {"aseeralkotb": {key: {"isbn": "9789953688978", "pages": 405}}}
        details = bd.extra_details(book, enrichment, dict(bd.DEFAULT_CONFIG))
        self.assertEqual((details["isbn"], details["pages"]), ("9789933583484", 405))


class InvalidIsbnTest(unittest.TestCase):
    def test_invalid_looked_up_isbns_are_dropped(self):
        self.assertFalse(bd.valid_isbn("6281072097868"))  # a shop barcode, not an ISBN
        self.assertFalse(bd.valid_isbn("978995368848"))   # 12 digits
        book = bd.Book(2, "الموريسكي", "حسن أوريد", "", "المركز الثقافي العربي", "رواية", "1-1", "")
        key = bd.edition_key(book.title, book.author, book.publisher)
        enrichment = {"neelwafurat": {key: {"edition": True, "isbn": "978995368848"}},
                      "aseeralkotb": {key: {"isbn": "9789953688848"}}}
        self.assertEqual(bd.extra_details(book, enrichment, dict(bd.DEFAULT_CONFIG))["isbn"], "9789953688848")
        self.assertTrue(bd.audit({"books": [{"id": "x", "title": "t", "isbn": "6281072097868"}]}, {"items": []}, {}))

    def test_added_publisher_keeps_the_earlier_work_match(self):
        book = bd.Book(2, "الموريسكي", "حسن أوريد", "", "المركز الثقافي العربي", "رواية", "1-1", "")
        old_key = bd.edition_key(book.title, book.author, "")
        enrichment = {"neelwafurat": {old_key: {"id": "aeb1-2", "cover": "https://www.neelwafurat.com/images/x.jpg",
                                                "edition": True, "isbn": "9789953688848", "price": 50, "currency": "QAR"}}}
        out = bd.extra_details(book, enrichment, dict(bd.DEFAULT_CONFIG))
        self.assertEqual(out["store"], bd.nwf_link("aeb1-2"))
        self.assertEqual(out["cover"], "https://www.neelwafurat.com/images/x.jpg")
        self.assertNotIn("isbn", out)   # never another edition's ISBN or price
        self.assertNotIn("price", out)
