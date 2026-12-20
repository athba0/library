"""Tests for scripts/isbn_scans.py (checking shelf-scan ISBNs).  Run:  python3 -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402
import isbn_scans  # noqa: E402


def book(row, title, shelf, isbn="", author="مؤلف"):
    return bd.Book(row=row, title=title, author=author, vol="", publisher="", category="رواية",
                   shelf=shelf, notes="", isbn=isbn)


ROWS = [
    book(2, "الطنطورية", "1-1", author="رضوى عاشور"),
    book(3, "موسم الهجرة إلى الشمال", "1-1", isbn="9789953893464", author="الطيب صالح"),
    book(4, "اللص والكلاب", "1-1", author="نجيب محفوظ"),
    book(5, "ثلاثية غرناطة", "1-2", author="رضوى عاشور"),
    book(6, "رجال في الشمس", "1-2", author="غسان كنفاني"),
    book(7, "عائد إلى حيفا", "1-2", author="غسان كنفاني"),
    book(8, "ما تبقى لكم", "1-2", author="غسان كنفاني"),
]
IDS = {b.row: book_id for b, book_id in bd.published_books(ROWS)}
SOURCES = {
    "9789770933015": [("الطنطورية: رواية", "دار الشروق", "Neel wa Furat")],
    "9786140250550": [("الحرافيش", "دار الشروق", "aseeralkotb")],
}


def export(*lines):
    head = "library-isbn-scans 1 · 2026-12-20 · 9\nid\tshelf\tpos\tisbn\tstatus\ttitle\tauthor\n"
    return head + "\n".join("\t".join(map(str, line)) for line in lines) + "\n"


class IsbnScansTest(unittest.TestCase):
    def test_parse_needs_the_format_line(self):
        with self.assertRaises(SystemExit):
            isbn_scans.parse("id\tshelf\n")
        scans = isbn_scans.parse("pasted from the phone:\n" + export((IDS[2], "1-1", 1, "9789770933015", "new", "الطنطورية", "رضوى عاشور")))
        self.assertEqual([(s.id, s.isbn, s.title) for s in scans], [(IDS[2], "9789770933015", "الطنطورية")])

    def test_verdicts(self):
        scans = isbn_scans.parse(export(
            (IDS[2], "1-1", 1, "9789770933015", "new", "الطنطورية", "رضوى عاشور"),           # a source agrees
            (IDS[3], "1-1", 2, "9789953893464", "same", "موسم الهجرة إلى الشمال", ""),        # already in J
            (IDS[4], "1-1", 3, "9786140250550", "new", "اللص والكلاب", ""),                  # a source says another title
            (IDS[5], "1-2", 1, "", "none", "ثلاثية غرناطة", ""),                             # no barcode
            ("gone1234", "1-2", 2, "9781847491169", "new", "رجال في الشمس", ""),            # id changed: title + shelf
            (IDS[7], "1-2", 3, "9780140449136", "new", "عائد إلى حيفا", ""),                 # unknown to every source
            (IDS[8], "1-2", 4, "9780140449137", "new", "ما تبقى لكم", ""),                   # bad check digit
            ("nothere", "9-9", 1, "9780804429573", "new", "كتاب لا وجود له", ""),            # no row
        ))
        verdicts = isbn_scans.check(scans, ROWS, SOURCES)
        got = {v.scan.title: (v.action, v.row) for v in verdicts}
        self.assertEqual(got["الطنطورية"], ("write", 2))
        self.assertEqual(got["موسم الهجرة إلى الشمال"], ("none", 3))
        self.assertEqual(got["اللص والكلاب"], ("hold", 4))
        self.assertEqual(got["ثلاثية غرناطة"], ("none", 5))
        self.assertEqual(got["رجال في الشمس"], ("write", 6))
        self.assertEqual(got["عائد إلى حيفا"], ("write", 7))
        self.assertEqual(got["ما تبقى لكم"], ("hold", 8))
        self.assertEqual(got["كتاب لا وجود له"], ("hold", None))
        self.assertIn("another title", next(v.reason for v in verdicts if v.row == 4))
        self.assertIn("Write to column J: 3", isbn_scans.report(verdicts))

    def test_one_isbn_for_two_titles_is_held(self):
        scans = isbn_scans.parse(export(
            (IDS[6], "1-2", 2, "9780140449136", "new", "رجال في الشمس", ""),
            (IDS[7], "1-2", 3, "9780140449136", "new", "عائد إلى حيفا", ""),
        ))
        self.assertEqual({v.action for v in isbn_scans.check(scans, ROWS, {})}, {"hold"})

    def test_an_isbn_column_j_gives_to_another_book_is_held(self):
        scans = isbn_scans.parse(export((IDS[4], "1-1", 3, "9789953893464", "new", "اللص والكلاب", "")))
        (v,) = isbn_scans.check(scans, ROWS, {})
        self.assertEqual(v.action, "hold")
        self.assertIn("row 3", v.reason)

    def test_titles_agree_and_isbn13(self):
        self.assertTrue(isbn_scans.titles_agree("الطنطورية", "الطنطورية: رواية"))
        self.assertTrue(isbn_scans.titles_agree("The Prophet", "The prophet (Penguin classics)"))
        self.assertFalse(isbn_scans.titles_agree("اللص والكلاب", "الحرافيش"))
        self.assertEqual(isbn_scans.isbn13("0-14-044913-2"), "9780140449136")
        self.assertEqual(isbn_scans.isbn13("9780140449137"), "")

    def test_published_book_ids_are_unique(self):
        # The page sends the ids of site/data/books.json (made by published_books()); a
        # scan can only find its row if no two books share one.
        import json
        books = json.loads((ROOT / "site" / "data" / "books.json").read_text(encoding="utf-8"))["books"]
        ids = [b["id"] for b in books]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == "__main__":
    unittest.main()
