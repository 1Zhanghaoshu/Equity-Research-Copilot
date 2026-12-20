"""Search official disclosure portals, then explicitly select PDFs for review."""
import argparse
import csv
import html
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


import pymupdf as pdf
import requests
from opencc import OpenCC

if __package__:
    from .extract import build, digest
else:
    from extract import build, digest

CN = "https://www.cninfo.com.cn/new/"
HK = "https://www1.hkexnews.hk"
TZ = timezone(timedelta(hours=8))
CONVERT = OpenCC("t2s")
FIELDS = ["id", "market", "code", "company", "date", "title", "url"]


def request(url, data=None, **kwargs):
    r = requests.request("POST" if data else "GET", url, data=data,
                         timeout=(12, 45), allow_redirects=False, **kwargs)
    if r.status_code != 200:
        raise ValueError(f"HTTP {r.status_code}: {url}")
    return r


def clean(s):
    return html.unescape(re.sub("<[^>]*>", "", s)).strip()


def norm(s):
    return CONVERT.convert("".join(s.split())).casefold()


def mainland(code, start, end):
    stocks = request(CN+"data/szse_stock.json").json()["stockList"]
    stock = next((s for s in stocks if s["code"] == code and s["category"] == "A股"), None)
    if not stock:
        raise ValueError("请核对沪深 A 股代码")
    results = []
    for page in range(1, 101):
        payload = dict(pageNum=page, pageSize=30, column="szse", tabName="fulltext",
                       stock=code+","+stock["orgId"], searchkey="", category="",
                       seDate=f"{start}~{end}", isHLtitle="true")
        data = request(CN+"hisAnnouncement/query", payload,
                       headers={"Referer": CN+"commonUrl/pageOfSearch?url=disclosure/list/search"}).json()
        rows = data["announcements"] or []
        for item in rows:
            if item["secCode"] != code:
                raise ValueError("返回证券代码不一致，停止")
            if (item.get("adjunctUrl") or "").lower().endswith(".pdf"):
                day = datetime.fromtimestamp(item["announcementTime"]/1000, TZ).date()
                results.append((item["secName"],day,clean(item["announcementTitle"]),
                                "https://static.cninfo.com.cn/"+item["adjunctUrl"].lstrip("/")))
        if not data.get("hasMore") and page*30 >= int(data["totalAnnouncement"]):
            return results
        if not rows:
            break
        time.sleep(0.6)
    raise ValueError("分页不完整，请缩短检索区间")


def hongkong(code, start, end, lang):
    text = request(HK+"/search/prefix.do", params=dict(callback="callback", lang=lang,
                   market="SEHK",name=code,type="A")).text.strip()
    stocks = json.loads(text.removeprefix("callback(").removesuffix(");"))["stockInfo"]
    stock = next((s for s in stocks if s["code"] == code), None)
    if not stock:
        raise ValueError("未找到精确港股代码")
    params = dict(sortDir=0,sortByOptions="DateTime",category=0,market="SEHK",
                  stockId=stock["stockId"],documentType=-1,fromDate=start.strftime("%Y%m%d"),
                  toDate=end.strftime("%Y%m%d"),title="",searchType=1,t1code=-2,
                  t2Gcode=-2,t2code=-2,rowRange=100,lang=lang)
    data = request(HK+"/search/titleSearchServlet.do", params=params).json()
    rows = json.loads(data["result"] or "[]")
    if data["hasNextRow"] or int(data["recordCnt"]) > len(rows):
        raise ValueError("港股结果超出单次上限，请缩短日期范围")
    results = []
    for row in rows:
        if code not in re.findall(r"\d+",row["STOCK_CODE"]):
            raise ValueError("返回证券代码不一致，停止")
        if row["FILE_LINK"].lower().endswith(".pdf"):
            day = datetime.strptime(row["DATE_TIME"][:10],"%d/%m/%Y").date()
            results.append((stock["name"],day,clean(row["TITLE"]),HK+row["FILE_LINK"]))
    return results


def safe_url(market, url):
    prefix = {"HK": HK+"/listedco/listconews/sehk/",
              "CN": "https://static.cninfo.com.cn/finalpage/"}[market]
    return (url.startswith(prefix) and ".." not in url and
            bool(re.fullmatch(r"[\w./-]+\.pdf",url[len(prefix):],re.I)))


def search(code, start, end, lang, keywords, output):
    if output.exists():
        raise FileExistsError(output)
    if not 0 <= (end-start).days <= 365:
        raise ValueError("日期范围应为 1 至 366 天")
    if re.fullmatch(r"[036]\d{5}", code) and lang == "ZH":
        market, rows = "CN", mainland(code, start, end)
    elif re.fullmatch(r"\d{5}", code):
        market, rows = "HK", hongkong(code, start, end, lang)
    else:
        raise ValueError("沪深输入六位代码，港股输入五位代码；EN 仅适用于港股")
    selected, seen = [], set()
    for name,day,title,url in rows:
        if not start <= day <= end or url in seen:
            continue
        if keywords and not any(norm(k) in norm(title) for k in keywords):
            continue
        if not safe_url(market,url):
            raise ValueError("公告链接不符合官方 PDF 路径，请核对")
        seen.add(url)
        selected.append([len(selected)+1,market,code,name,day,title,url])
    with output.open("x",newline="",encoding="utf-8-sig") as fp:
        writer = csv.writer(fp)
        writer.writerow(FIELDS)
        for values in selected:
            writer.writerow(["'"+v if isinstance(v,str) and v.startswith(("=","+","-","@")) else v for v in values])
            print(*values[:6])
    print(f"{len(selected)} PDF | {output}")


def download(row, path):
    url = row["url"]
    if not safe_url(row["market"],url):
        raise ValueError("仅允许官方 PDF 链接")
    buf = bytearray()
    with request(url,stream=True) as response:
        for block in response.iter_content(65536):
            buf.extend(block)
            if len(buf)>100*1024*1024:
                raise ValueError("单份文件超过 100 MiB")
    if not buf.startswith(b"%PDF-"):
        raise ValueError("返回的不是 PDF")
    with pdf.open(stream=buf,filetype="pdf") as doc:
        if doc.needs_pass or not len(doc):
            raise ValueError("加密或空文档")
    with path.open("xb") as fp:
        fp.write(buf)


def fetch(manifest, ids, out, rules=None, full_page=False):
    with manifest.open(encoding="utf-8-sig",newline="") as fp:
        rows = list(csv.DictReader(fp))
    by_id = {int(r["id"]):r for r in rows}
    if len(rows)!=len(by_id) or len(set(ids))!=len(ids) or not set(ids)<=by_id.keys():
        raise ValueError("请核对编号，不可重复或超出清单")
    if not ids or any(not safe_url(by_id[i]["market"],by_id[i]["url"]) for i in ids):
        raise ValueError("请选择有效公告")
    out.mkdir(parents=True,exist_ok=False)
    sources = {}
    for i in ids:
        row = by_id[i]
        file = out / f"notice-{i:04d}.pdf"
        download(row,file)
        sources[file] = {**row,"sha256":digest(file),"downloaded":datetime.now(TZ).isoformat()}
        (out/f"{file.stem}.json").write_text(json.dumps(sources[file],ensure_ascii=False,indent=2),encoding="utf8")
        print(file,row["title"])
    if rules:
        print(build(rules,out/"evidence.xlsx",list(sources),full_page,sources))


def review(folder, rules, output, full_page=False):
    sources = {}
    for path in sorted(folder.glob("notice-*.json")):
        row = json.loads(path.read_text(encoding="utf8"))
        file = path.with_suffix(".pdf")
        if not safe_url(row["market"], row["url"]) or digest(file) != row["sha256"]:
            raise ValueError(f"来源或文件校验失败：{file}")
        sources[file] = row
    if not sources:
        raise ValueError("目录内缺少已下载公告及来源记录")
    print(build(rules,output,list(sources),full_page,sources))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("search")
    s.set_defaults(func=search)
    s.add_argument("code")
    s.add_argument("start",type=date.fromisoformat)
    s.add_argument("end",type=date.fromisoformat)
    s.add_argument("output",type=Path)
    s.add_argument("--lang",choices=["ZH","EN"],default="ZH")
    s.add_argument("-k","--keywords",action="append",default=[])
    f = sub.add_parser("fetch")
    f.set_defaults(func=fetch)
    f.add_argument("manifest",type=Path)
    f.add_argument("out",type=Path)
    f.add_argument("ids",type=int,nargs="+")
    f.add_argument("--rules",type=Path)
    f.add_argument("--full-page",action="store_true")
    t = sub.add_parser("review")
    t.set_defaults(func=review)
    t.add_argument("folder",type=Path)
    t.add_argument("rules",type=Path)
    t.add_argument("output",type=Path)
    t.add_argument("--full-page",action="store_true")
    opts = vars(p.parse_args())
    fn = opts.pop("func")
    try:
        fn(**opts)
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,re.error) as exc:
        p.error(str(exc))


