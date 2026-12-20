# 按编号下载公告

在仓库根目录使用 Python 3.11+。基础版只需原来的 requirements.txt，联网版使用以下依赖。

~~~bash
python -m pip install -r requirements-online.txt
python scripts/announcements.py search 002315 2025-04-01 2025-04-30 sz.csv -k 一季度
python scripts/announcements.py search 600519 2025-04-01 2025-04-30 sh.csv -k 季度报告
python scripts/announcements.py search 00700 2025-03-01 2025-03-31 hk.csv -k 业绩
python scripts/announcements.py search 00700 2025-03-01 2025-03-31 en.csv --lang EN -k results
~~~

沪深 A 股用六位代码，港股用五位含前导零。日期是公告披露日期，含首尾，每次至多 366 天。关键词按标题子串匹配，多个 -k 取并集；中文标题兼容简繁字形，不做语义翻译。省略关键词列出区间内返回的 PDF。港股默认中文，英文单独查询。遇结果过多请缩短日期范围。未覆盖非 PDF、历史退市代码或未被门户列出的文件。

先打开 CSV 核对代码、日期、标题与域名，按原始清单的 id 选择。保留原文件，不要通过 Excel 另存而丢失前导零。仅使用自行检索且未经修改的清单。下面的 1 只是示例，按自己的清单替换，可传多个编号。

~~~bash
python scripts/announcements.py fetch sz.csv downloads/sz 1
python scripts/announcements.py review downloads/sz examples/quarter.json sz-review.xlsx --full-page
~~~

已有适配规则时，可直接运行以下命令，目录必须是新目录。

~~~bash
python scripts/announcements.py fetch sz.csv downloads/another 1 --rules examples/quarter.json
~~~

下载后按编号保存 PDF 和来源 JSON，单文件上限 100 MiB。中断时已完成文件保留，可在新目录重试其余编号。review 从同一下载目录读取已保存的来源记录，核对文件哈希并生成含公告来源表的 Excel，不发起网络请求。每份底稿单独保留，勿跨清单混合编号。

示例规则适配数值前标注单位、并且首列金额明确保留两位小数的模板。命名组 value 和 unit 支持任意先后顺序。表头、负号、列数与小数精度变化都会影响匹配，表格内容去空白后相邻数字可能拼接，须对照截图核对。

数据来自[巨潮资讯](https://www.cninfo.com.cn/)及[披露易](https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=zh)公开页面所用查询服务，非保证稳定的数据接口。仅按需访问，遵守站点使用条款。遇超时、限流、跳转和页面变动时暂停并回官网核验，也可以手工下载后走本地流程。联网过程向门户发送证券代码、日期及语言等查询参数，关键词在本地匹配。下载内容仍须人工确认证券主体和版本。
