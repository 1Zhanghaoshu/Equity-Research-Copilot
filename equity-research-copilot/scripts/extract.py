"""Local PDF -> evidence workbook. Rules have two groups: number and unit."""
import argparse
import hashlib
import json
import math
import re

from collections import Counter
from io import BytesIO
from pathlib import Path

import pymupdf as pdf
from openpyxl import Workbook
from openpyxl.drawing.image import Image
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def collect(page, rules, full_page=False):
    # Map each normalized character back to its original glyph rectangle.
    chars, boxes = [], []
    for block in page.get_text("rawdict", flags=pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for glyph in span["chars"]:
                    for ch in glyph["c"]:
                        if not ch.isspace():
                            chars.append(ch)
                            boxes.append(glyph["bbox"])
    text = "".join(chars)
    for label, rule in rules.items():
        for m in rule.finditer(text):
            if not m[1] or not m[2]:
                raise ValueError(f"{label} 必须同时捕获数值和单位")
            box = pdf.Rect()
            for b in boxes[m.start():m.end()]:
                box |= pdf.Rect(b)
            box *= page.rotation_matrix
            clip = pdf.Rect(0, box.y0-86, page.rect.width, box.y1+43) & page.rect
            if full_page:
                clip = page.rect
            if clip.is_empty:
                raise ValueError(f"无法定位 {label}，请检查第 {page.number+1} 页")
            scale = min(2.2, 1350 / clip.width, 1800 / clip.height)
            pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=clip, annots=False)
            value, unit = (m["value"], m["unit"]) if "value" in rule.groupindex else (m[1], m[2])
            yield (label, value, unit, page.number+1, text[max(0,m.start()-45):m.end()+45],
                   ", ".join(str(round(x,1)) for x in box), pix.tobytes("png"))
    if not text:
        yield None


def sheet(wb, name, names, widths):
    ws = wb.create_sheet(name)
    ws.freeze_panes = "A2"
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 85
    write(ws, names, 30, header=True)
    for cell, width in zip(ws[1], widths):
        ws.column_dimensions[cell.column_letter].width = width
    return ws


def write(ws, values, height, header=False):
    row = ws.max_row + 1 if not header else 1
    ws.row_dimensions[row].height = height
    bg = "15334D" if header else ("EAF3F6" if row % 2 == 0 else "F7FAFC")
    for i, value in enumerate(values, 1):
        c = ws.cell(row, i)
        c.value = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f]", "", str(value))
        c.data_type = "s"  # PDF text is never an Excel formula.
        c.fill = PatternFill("solid", fgColor=bg)
        c.font = Font(name="Microsoft YaHei", size=11, bold=header or i == 1,
                      color="FFFFFF" if header else ("006963" if i == 1 else "18364E"))
        c.alignment = Alignment(vertical="center", wrap_text=True, indent=1)
    return row


def build(config, output, files, full_page=False, sources=None):
    if output.exists():
        raise FileExistsError(f"请指定新文件名，已存在 {output}")
    if output.suffix.lower() != ".xlsx":
        raise ValueError("输出文件必须为 .xlsx")
    rules = {k: re.compile(v) for k,v in json.loads(config.read_text("utf-8-sig")).items()}
    if not rules or any(not k.strip() or r.groups != 2 or (r.groupindex and set(r.groupindex) != {"value","unit"}) for k,r in rules.items()):
        raise ValueError("每个指标需有名称和两个捕获组（数值、单位）")
    wb = Workbook()
    wb.remove(wb.active)
    main = sheet(wb, "候选证据", ["01   原始数据（待核）","02   出处与位置","03   原页截图（上下文）"], [29,38,101])
    review = sheet(wb, "人工复核", ["编号","文件","指标","数值原文","单位","PDF页序","提示","复核状态","期间与复核意见","原文片段（去空白）","命中框 pt","文件 SHA-256"], [13,26,22,17,10,12,28,16,33,65,30,28])
    prior = {}
    seen, pages, hits, idx = set(), 0, 0, 0
    for file in files:
        sha = digest(file)
        if sha in seen:
            raise ValueError(f"文件内容重复：{file.name}")
        seen.add(sha)
        with pdf.open(file) as doc:
            if not doc.is_pdf or doc.needs_pass:
                raise ValueError(f"需要可读取的 PDF：{file.name}")
            pages += len(doc)
            rows, blanks = [], []
            for page in doc:
                for result in collect(page, rules, full_page):
                    if result is None:
                        blanks.append(str(page.number+1))
                    else:
                        rows.append(result)
        counts = Counter(r[0] for r in rows)
        for label in rules:
            if not counts[label]:
                rows.append((label,"","","","","",None))
        if blanks:
            rows.append(("页面检查","","",",".join(blanks),"","",None))
        for name, num, unit, pg, snippet, coords, png in rows:
            idx += 1
            key = f"E{idx:04d}"
            flag = "未命中，查原文" if not pg else "无文本页，需人工检查"
            if png:
                hits += 1
                flag = "同文件多处，核对期间" if counts[name]>1 else "核对口径与期间"
                signature = (name, num.replace(',', ''), unit)
                if signature in prior:
                    flag += ' / 同值见 ' + prior[signature]
                prior.setdefault(signature, key)
                img = Image(BytesIO(png))
                ratio = min(630 / img.width, 458 / img.height)
                img.width, img.height = img.width * ratio, img.height * ratio
                r = write(main, [f"{name}\n{num} {unit}",f"{key}   /   PDF 第 {pg} 页\n{file.name}",""], max(86,math.ceil(img.height*.75)+8))
                main.add_image(img, f"C{r}")
            write(review,[key,file.name,name,num,unit,pg,flag,"待复核","",snippet,coords,sha],85)
    dv = DataValidation(type="list",formula1='"待复核,已确认,需补证,排除"',showErrorMessage=True)
    review.add_data_validation(dv)
    dv.add(f"H2:H{review.max_row}")
    review.auto_filter.ref = review.dimensions
    if sources:
        provenance = sheet(wb, "公告来源", ["文件","市场","代码","公司","披露日期","标题","原始 PDF","SHA-256","下载时间"], [26,10,12,22,16,55,62,32,28])
        for file, source in sources.items():
            if digest(file) != source["sha256"]:
                raise ValueError("原文件已变化")
            row = write(provenance, [file.name]+[source[k] for k in
                        ("market","code","company","date","title","url","sha256","downloaded")],75)
            provenance.cell(row,7).hyperlink = source["url"]
    buffer = BytesIO()
    wb.save(buffer)
    with output.open("xb") as fp:
        fp.write(buffer.getvalue())
    return {"files":len(seen),"pages":pages,"hits":hits,"review_rows":idx}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("files",nargs="+",type=Path)
    parser.add_argument('--full-page', action='store_true')
    args = parser.parse_args()
    try:
        print(build(args.config, args.output, args.files, args.full_page))
    except (OSError, ValueError, re.error, RuntimeError) as exc:
        parser.error(str(exc))



