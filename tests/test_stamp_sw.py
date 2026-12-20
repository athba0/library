"""Tests for scripts/stamp_sw.py (the offline copy).  Run:  python3 -m unittest discover -s tests -v"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import stamp_sw  # noqa: E402

SITE = ROOT / "site"


class StampTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.site = self.tmp / "site"
        shutil.copytree(SITE, self.site)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_the_committed_worker_is_not_stamped(self):
        # A stamped sw.js in the repo would keep a stale list on every local preview.
        source = (SITE / "sw.js").read_text(encoding="utf-8")
        self.assertIn("const VERSION = 'dev';", source)
        self.assertIn("const FILES = [];", source)

    def test_every_page_file_is_kept_and_covers_are_not(self):
        version, files = stamp_sw.stamp(self.site)
        on_disk = {p.relative_to(SITE).as_posix() for p in SITE.rglob("*") if p.is_file()}
        for name in on_disk:
            if name.startswith("covers/") or name == "sw.js" or Path(name).name.startswith("."):
                self.assertNotIn(name, files)
            else:
                self.assertIn(name, files)
        for needed in ("index.html", "js/app.js", "js/scan.js", "js/ean.js", "data/books.json",
                       "data/wishlist.json", "data/fair.json", "fair/hall3.jpg", "manifest.webmanifest"):
            self.assertIn(needed, files)
        source = (self.site / "sw.js").read_text(encoding="utf-8")
        self.assertIn(f"const VERSION = '{version}';", source)
        self.assertIn('"js/views/own.js"', source)

    def test_version_follows_the_files_and_stamping_twice_changes_nothing(self):
        first, _ = stamp_sw.stamp(self.site)
        stamped = (self.site / "sw.js").read_text(encoding="utf-8")
        again, _ = stamp_sw.stamp(self.site)
        self.assertEqual(first, again)
        self.assertEqual(stamped, (self.site / "sw.js").read_text(encoding="utf-8"))
        with open(self.site / "data" / "books.json", "a", encoding="utf-8") as f:
            f.write("\n")
        changed, _ = stamp_sw.stamp(self.site)
        self.assertNotEqual(first, changed)

    def test_a_worker_without_the_markers_is_refused(self):
        (self.site / "sw.js").write_text("const VERSION = 'dev';\n", encoding="utf-8")
        with self.assertRaises(SystemExit):
            stamp_sw.stamp(self.site)


if __name__ == "__main__":
    unittest.main()
