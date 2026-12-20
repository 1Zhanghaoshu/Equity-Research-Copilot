import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as pdf
from openpyxl import load_workbook

from examples.demo import create
from scripts.extract import build

CONFIG = Path(__file__).resolve().parents[1] / "examples" / "metrics.json"


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "=test.pdf"
        self.out = self.root / "out.xlsx"
        create(self.src)

    def test_demo(self):
        stats = build(CONFIG, self.out, [self.src])
        self.assertEqual(stats, dict(files=1, pages=2, hits=4, review_rows=5))
        a,b = load_workbook(self.out).worksheets
        self.assertEqual((a.max_column, a.max_row, len(a._images)), (3,5,4))
        self.assertEqual([b[f"D{i}"].value for i in range(2,7)],
                         ["2,300","860.20","2,640","1,310.60",None])
        self.assertEqual(b["B2"].data_type, "s")
        self.assertIn("未命中", b["G6"].value)
        self.assertIn("多处", b["G2"].value)
        self.assertEqual(b["H2"].value,"待复核")
        self.assertEqual(b["F4"].value,"2")
        self.assertIn(b["A4"].value, a["B4"].value)
        self.assertGreater(a._images[0].width, a._images[0].height)

    def test_full_and_repeated(self):
        extra = self.root / "extra.pdf"
        with pdf.open(self.src) as doc:
            doc.new_page()
            doc.save(extra)
        build(CONFIG,self.out,[self.src,extra],full_page=True)
        a,b = load_workbook(self.out).worksheets
        self.assertIn("同值",b["G7"].value)
        self.assertIn("无文本",b["G12"].value)
        self.assertGreater(a._images[0].height,a._images[0].width)

    def test_no_overwrite(self):
        self.out.write_bytes(b"old")
        with self.assertRaises(FileExistsError):
            build(CONFIG,self.out,[self.src])
        self.assertEqual(self.out.read_bytes(),b"old")

    def test_duplicate_document(self):
        with self.assertRaisesRegex(ValueError,"重复"):
            build(CONFIG,self.out,[self.src,self.src])
        self.assertFalse(self.out.exists())

    def test_bad_rule(self):
        bad = self.root / "bad.json"
        bad.write_text(json.dumps({"x":"(x)"}))
        with self.assertRaises(ValueError):
            build(bad,self.out,[self.src])
