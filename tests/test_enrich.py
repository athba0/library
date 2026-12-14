"""Tests for the matching rules in scripts/enrich.py (no network)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_data as bd  # noqa: E402
import enrich  # noqa: E402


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


class StoreCardTest(unittest.TestCase):
    def test_full_title_markup_is_removed(self):
        self.assertEqual(enrich.text_of("<t style='display: inline-block; direction: ltr;'>روميو وجولييت</t>"),
                         "روميو وجولييت")


if __name__ == "__main__":
    unittest.main()
