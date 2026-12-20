"""Generate an original, fictional, text-based PDF for the offline demo."""
import sys
from pathlib import Path

import pymupdf as pdf


def create(path):
    with pdf.open() as doc:
        for period, users, amount in [
            ("2025年上半年", "2,300", "860.20"),
            ("2025年前三季度", "2,640", "1,310.60"),
        ]:
            page = doc.new_page()
            for y, size, text in [
                (70, 20, "示例云科技　经营数据简报"),
                (122, 14, period + "　模拟数据，仅供演示"),
                (170, 13, f"期末在约会员数为{users}位，不含试用账户。"),
                (204, 13, f"年初至报告期末，订阅业务现金收入为{amount}万元。"),
                (235, 11, "现金收入与会计确认收入的口径不同。"),
            ]:
                page.insert_text((48, y), text, fontname="china-s", fontsize=size)
        with Path(path).open("xb") as out:
            out.write(doc.tobytes(deflate=True))


if __name__ == "__main__":
    create(sys.argv[1])
