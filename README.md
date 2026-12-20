# Equity Research Copilot · 行研证据助手

Equity Research Copilot 是一套基于大语言模型与 Python 构建的人机协同行业研究工作流，面向证券研究中的信息检索、财报解析与数据核验场景。支持沪深A股及港股上市公司公告联网检索、关键词筛选与批量下载，通过 AI 辅助拆解研究需求、制定指标提取规则，自动完成 PDF 解析、关键数据提取及原文截图定位。创新采用“数据结果—原文出处—证据截图”三列式溯源机制，结合人工审核、重复提示与异常标记，生成结构化 Excel 研究底稿，提升研究效率、数据可追溯性与研究流程规范性。
从一批财报里找出同一个指标，回到原页确认它的期间和单位。输出的 Excel 将**候选值、出处、原文截图**并排展示，另附人工复核表。适用于公司跟踪、季报更新和报告数据回查。

A Codex skill and local Python tool for equity research. Extract candidate metrics from searchable PDFs into an Excel workbook with page references, source images and a human review queue. The extractor needs no API key.

![模拟数据生成的 Excel 前两条候选证据](docs/preview.png)

*图中为虚构公司的示例数据，取自实际 Excel 工作簿。*

## 一次研究更新

示例公司前三季度订阅现金收入为 1,310.60 万元。如何查出第三季度收入，并判断客户续费是否改善？

|步骤|分工|交付|
|---|---|---|
|明确问题|研究者定义期间、口径与反证，Codex 列出待查资料|[任务卡](references/review.md)|
|筛选来源|Codex 在授权范围内读样本，建议分级、别名和检索规则，研究者确认|[规则示例](examples/metrics.json)|
|批量取证|Python 按页定位关键词，保留命中位置与原始页面图像|三列候选证据|
|逐条审核|研究者核对截图、上下文和期间，标明是否采纳|人工复核表|
|解释变化|确认后由 Codex 辅助复算，研究者判断证据是否足够|有公式及出处的更新说明|

从前三季度扣除上半年 860.20 万元，第三季度订阅现金收入为 **450.40 万元**。在约会员净增 340 位，仍缺当期到期会员及实际续费人数，无法据此计算续费率。

## 本地复现

在仓库根目录使用 Python 3.11 或更高版本，建议独立虚拟环境。实测 Windows、Python 3.13。首次安装依赖需要可用的软件源。

~~~bash
python -m pip install -r requirements.txt
python examples/demo.py demo.pdf
python scripts/extract.py examples/metrics.json demo.xlsx demo.pdf
python scripts/extract.py examples/metrics.json full.xlsx demo.pdf --full-page
python -m unittest discover -s tests -v
~~~

预期读入 1 个文件、2 页，生成 4 条带图证据和 5 条复核记录。第 5 条是特意留空的续费率。重复执行请换输出名，工具拒绝覆盖。图片随工作簿嵌入，原始 PDF 由使用者保管。建议在桌面 Excel 打开，在复核表筛选，保留主表行序以免浮动图片错位。

## 用自己的资料

只需 Python 时，复制指标 JSON 到仓库外，按实际用词修改。每个规则匹配一页去空白文本，必须恰有两个捕获组，依次为数值原文、单位。先用一份文件小批试跑，再把多份 PDF 路径逐个传入。只运行可信规则，避免复杂回溯。不同内容的文件仍可能包含相同披露，同值提示仅供排查。完全相同的文件会中止本次运行。

~~~bash
python scripts/extract.py my-rules.json review.xlsx report-H1.pdf report-Q3.pdf
~~~

使用 Codex 时，可直接让它读取本仓库 [SKILL.md](SKILL.md)，或将仓库内容放入个人技能目录下的 equity-research-copilot 文件夹。示例请求如下。

> 使用 $equity-research-copilot，研究示例云科技第三季度订阅现金收入和续费情况。只读 demo.pdf。先解释需要的证据和口径，再按样本拟规则，生成一份新的 Excel。未命中项单列，等我确认后再判断。

本地提取脚本不联网、不调用模型。Codex 阅读材料时适用所用模型环境的数据处理设置，不能将整个协作过程视为离线。只在获准环境处理资料，未经授权的文件不要交给模型。导出表含原文、文件名与截图，发布前另行审查。

## 边界与依赖

- 当前支持可提取文本的 PDF。扫描件、跨页表格、复杂多栏和仅表头标注单位的报表需要人工检查。无文本页提示不能发现所有混合扫描页面。
- 截图默认取命中位置附近的全宽区域。缺少表头时用 --full-page 重新生成全页版本。页序从 1 开始，未必等于印刷页码。命中框单位为 PDF 点，按旋转后页面定位。
- 状态下拉框用于人工记录，程序不判定真实性。缺失不填零，复核前不据此形成投资判断。基础版不含联网下载，两个版本均不提供自动估值或 OCR。
- [PyMuPDF](https://pymupdf.readthedocs.io/) 读取和渲染 PDF，[openpyxl](https://openpyxl.readthedocs.io/) 写入工作簿，[Pillow](https://pillow.readthedocs.io/) 处理图片。依赖各自的授权条款见对应项目。本仓库暂未附加项目许可证。

## v0.2.0 可选联网检索

支持沪深 A 股和港股。按证券代码、披露日期和标题关键词生成候选清单，选择编号后下载，再生成附原始公告链接的底稿。港股支持繁体中文与英文，中文标题兼容简繁检索。[安装和使用示例](docs/announcements.md)

