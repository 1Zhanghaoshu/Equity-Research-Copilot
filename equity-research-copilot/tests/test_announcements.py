import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, MagicMock
from openpyxl import load_workbook
from examples.demo import create

try:
    from scripts import announcements as a
except ModuleNotFoundError as exc:
    if exc.name not in ("opencc","requests"):
        raise
    raise unittest.SkipTest("install requirements-online.txt")

DAY = date(2025,3,19)
URL = a.HK + "/listedco/listconews/sehk/2025/0319/sample.pdf"


class AnnouncementTests(unittest.TestCase):
    def test_hosts(self):
        self.assertTrue(a.safe_url("HK",URL))
        for url in [URL.replace(".hk/",".hk.invalid/"),URL+"/../evil.pdf","file:///report.pdf"]:
            self.assertFalse(a.safe_url("HK",url))

    def test_incomplete(self):
        prefix, page = MagicMock(), MagicMock()
        prefix.text = 'callback({"stockInfo":[{"code":"00700","stockId":7609}]});'
        page.json.return_value = {"result":"[]","hasNextRow":True}
        with patch.object(a,"request",side_effect=[prefix,page]):
            with self.assertRaisesRegex(ValueError,"缩短"):
                a.hongkong("00700",DAY,DAY,"ZH")

    def test_filter_fetch_review(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest, out = root/"list.csv", root/"downloads"
            with patch.object(a,"hongkong",return_value=[("示例",DAY,"全年業績",URL)]*2):
                a.search("00700",DAY,DAY,"ZH",["业绩"],manifest)
            self.assertEqual(len(manifest.read_text(encoding="utf-8-sig").splitlines()),2)
            with self.assertRaises(ValueError):
                a.fetch(manifest,[2],out)
            self.assertFalse(out.exists())
            src = root/"sample.pdf"
            create(src)
            config = root/"rules.json"
            config.write_text(json.dumps({"会员":"在约会员数为(?P<value>[0-9,]+)(?P<unit>位)"}))
            with patch.object(a,"request") as call:
                call.return_value.__enter__.return_value.iter_content.return_value = [src.read_bytes()]
                a.fetch(manifest,[1],out,config)
                call.assert_called_once()
            wb = load_workbook(out/"evidence.xlsx")
            self.assertEqual(wb["公告来源"]["G2"].hyperlink.target, URL)
            self.assertEqual(wb["人工复核"]["D2"].value, "2,300")
            (out/"notice-0001.pdf").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                a.review(out,config,root/"out.xlsx")
