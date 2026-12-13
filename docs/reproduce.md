# 本地复现

## 前四册实验报告

01–04 册从[统一文字、TeX 与 SVG 源码](publication/course-reports/README.md)编译：在仓库根目录运行 `python -m src.course_reports`。本地构建使用根目录 `封面封底/` 中保留署名信息的封面和封底；该目录被忽略，不进入 Pages 发布名单。公开版另用脱敏封面构建。第 05 册的完整正文、冻结表和图证合并规则见[期末研究源码](publication/final-study/README.md)。Word 正文和表格为原生可编辑对象，图表逐幅插入；正文自然流动，仅大章节另起页，不把整页 PDF 转成截图。

## Word 字体与版式

五册 Word 由 Windows 桌面版 Microsoft Word 和 pywin32 完成目录更新与字体嵌入。构建时读取 Word 生成的嵌入字体及关联信息，保留原有内容、样式、分节、页眉页脚与插图。发布检查逐一解析字体文件，并核对中文、拉丁文及第五册公式所需字形。宋体和黑体按 Word 的保存结果嵌入字形子集，新增文字时建议安装相同版本的字体。跨平台打印以配套 PDF 为准。

## 首次克隆

```powershell
python scripts/restore-snapshots.py
```

Git 中的 `data/snapshot/research.json.gz` 和 `scenario-monthly.csv.gz` 是无损压缩副本。脚本用大小和 SHA-256 校验展开结果，不覆盖内容不同的已有文件。更新冻结快照时，压缩副本和 `compressed-snapshots.json` 要同步提交；其余分析和绘图文件无需还原。

期末报告由 `docs/publication/final-study-body.tex`、`editorial-study.tex` 和 `src/research/` 生成。图件与复算表按冻结源表重新组装，校样写入 `.build/`。

## 主工作流

| 目的 | 命令 | 输入与输出 |
| --- | --- | --- |
| 检查路径、封面和文档链接 | `python tests/verify_layout.py` | 无需下载；加 `--local-data` 核对原始文件及仓库清单 |
| 构建五份新版校样和工作台 | `python -m src.research.edition` | `.build/research/editorial/` 和 `.build/workbench/`；不替换正式 PDF |
| 同时更新第 05 册正式 PDF 和 Word | `python -m src.research.final_study --publish` | 其余报告不变；已有同一冻结快照的 TeX 图件时可加 `--reuse-charts` |
| 单独构建交互工作台 | `python -m src.research.edition --site-only` | 打开 `.build/workbench/index.html` 进入首页，或打开 `workbench.html` 直接浏览五册报告及图表 |
| 从本地冻结输入复算 | `pwsh -NoProfile -File ./scripts/rebuild-research.ps1` | DuckDB 分区复算、推断、模型、缓存边回放、中国归档校验及新版校样 |

将 `.build/workbench/` 整个目录放到静态站点。首页从同一目录下的 assets 加载字体、机场照片和背景视频。`workbench.html` 读取相对路径下的字体、图表和交互库，支持离线阅读。网站只需要 `assets/` 和 `charts/` 中的绘图数据及前端库，不需要 Python、Shiny 服务或源归档。可选用 `python -m http.server 8790 --bind 127.0.0.1 --directory .build/workbench` 测试 HTTP 访问。当前工作台通过 `src.research.pages_release` 发布。

## GitHub Pages

每轮网站修改都在本地验证后发布到 Pages。只改界面、交互或网站资源时，使用：

```powershell
python -m src.research.edition --site-only
python tests/verify_landing.py
python tests/verify_workbench.py
python -m src.research.pages_release --frontend-only --push
```

前端发布要求正式成品和图表数据的摘要与线上一致。去掉 `--push` 只生成 `.build/pages/`，不改远程。五册报告更新时可保留线上交互图数据。按下列顺序构建脱敏校样、校订页码索引并发布：

```powershell
$env:PYTHONPATH = (Get-Location).Path
python -m src.course_reports --public
python -m src.research.final_study --public
python tests/verify_course_reports.py --public --word-render
python tests/verify_final_study.py --public --word-render --pdf .build/research/editorial/public/05.pdf --docx ".build/research/editorial/public/05-期末研究报告.docx"
python -m src.course_pdf_index --output web/edition/course-pdf-pages.json
python -m src.research.edition --site-only --public-proofs
python tests/verify_landing.py
python tests/verify_workbench.py
python tests/verify_course_site.py --site .build/workbench
python -m src.course_release --push
```

仅更新第 05 册时，先运行 `python -m src.research.final_study --reuse-charts --public` 生成使用脱敏封面封底的公开校样；随后用 `python tests/verify_final_study.py --public --word-render --pdf .build/research/editorial/public/05.pdf --docx ".build/research/editorial/public/05-期末研究报告.docx"` 检查这对公开文件。通过后再运行 `python -m src.course_release --report-only 05 --push` 发布，并同步锁定新版 PDF 的补充图跳转页码。此流程不替换前四册或工作台数据，也不覆盖本地署名版。

仅更新前四册时，先运行 `python -m src.course_reports --public`，再使用 `$env:PYTHONPATH = (Get-Location).Path; python tests/verify_course_reports.py --public --word-render` 检查公开校样；发布命令改为 `python -m src.course_release --labs-only --push`，保留已经上线的第 05 册和工作台数据。

五册与交互工作台一起更新时，先完成以下检查，再同步到 Pages。发布脚本从脱敏校样目录取 PDF 和 Word，以校样的 SHA-256 锁定网页跳图索引。

```powershell
$env:PYTHONPATH = (Get-Location).Path
python -m src.course_reports --public
python -m src.research.final_study --public
python tests/verify_course_reports.py --public --word-render
python tests/verify_final_study.py --public --word-render --pdf .build/research/editorial/public/05.pdf --docx ".build/research/editorial/public/05-期末研究报告.docx"
python -m src.course_pdf_index --output web/edition/course-pdf-pages.json
python -m src.research.edition --site-only --public-proofs
python tests/verify_landing.py
python tests/verify_workbench.py
python -m src.research.pages_release --push
```

发布使用允许名单，包括五册 PDF、Word、图册 SVG、站点所需资源和可重建源码。不会提交工作区中其他文件或原始数据。完整发布的回执 `.build/pages-release.json` 记录远程提交及线上散列验收。按册发布的回执位于 `.build/course-reports/receipt.json`。只更新交互图及工作台、保留五册报告时，先通过工作台验收，再运行 `python -m src.research.pages_release --charts-only --push`；该模式要求保留全部已发布图号，并禁止替换 PDF/Word。只有在确实要同时更新公开报告和整套站点数据时，才使用 `python -m src.research.pages_release --push`。

第五册补充图的页码由报告 PDF 的印刷图注生成，链接只用于 SHA-256 相同的版本。修改补充图导航后，使用 `python -m src.research.edition --site-only --public-proofs` 生成包含公开版页码的站点，验收首页和工作台后按前端发布流程部署。

### 仅补报告同源交互图

| 工作台图号 | 实验报告原图 | 第 05 册本地 / 线上附录图号 |
| --- | --- | --- |
| `E14` | `01-03` 两类月度归档的覆盖 | F.1 / F.2 |
| `E15` | `01-17` 数据采集工作流程 | F.7 / F.15 |
| `E16` | `02-16` 预处理样本路径 | F.14 / F.30 |
| `E17` | `03-30` 统计分析任务流程 | F.16 / F.60 |
| `E18` | `04-23` 数据挖掘实验流程 | F.19 / F.80 |

同一幅图在实验册与第 05 册共用 `charts/E##.js`。图号 `NN-NN` 对应 `docs/publication/course-reports/figures/NN-NN.svg`，不是工作台图号。位置按实际 PDF 的图注和版本校验，不能把本地页码或附录图号用作线上链接。原有 `A03` 只有相关论述引用，未确认有一一对应的报告图，按本轮只增不改的要求继续保留。

这批新增图的发布在 `.build/report-chart-release/` 隔离完成，不覆盖其他改版工作中的站点与校样：

```powershell
python -m src.research.edition --site-only --site-directory .build/report-chart-release/workbench
python -m src.research.pages_release --add-report-charts
$env:WORKBENCH_SITE = '.build/report-chart-release/pages'
$env:WORKBENCH_QA = '.build/report-chart-release/qa'
python tests/verify_landing.py
python tests/verify_workbench.py
python -m src.research.pages_release --add-report-charts --push
```

`--add-report-charts` 只发布上表的交互绘图、目录及引用，不发布重新生成的旧图、本地封面或报告。它会拒绝覆盖已上线的同名图；线上验收回执为 `.build/report-chart-release/receipt.json`。这次发布后，常规报告或站点更新继续用上一节的相应入口。

## 视觉系统

| 目的 | 命令 | 输出 |
| --- | --- | --- |
| 重绘 U 系列（24 幅） | `python -m src.research.figures` | `docs/figures/U*.pdf`、`data/figure-data/U*.csv`、登记表 |
| 生成 N 系列（32 幅） | `python -m src.research.figures_extra` | `docs/figures/N*.pdf`、源表、登记表合并 |
| 编译图表图集 | `python -m src.research.atlas` | `.build/research/atlas/atlas.pdf`；交付副本 `docs/upgrade/figure-atlas.pdf` |
| 自动视觉检查 | `python -m src.research.visual_qa` | `.build/research/visual-qa/`、`docs/upgrade/pdf_visual_qa.md` |
| 设计系统回归 | `python tests/test_visualization.py` | 8 项测试：配色、字号、版心、色盲 |

U、N 系列为历史绘图和复算资产。新版 P/A/B/S/M/E/D 系列按 A4 172 mm 通栏与 82 mm 单栏重绘，二维图尽量保留矢量；两张 3D 曲面以 3 倍分辨率嵌入 PDF，在工作台中用 WebGL 绘制。[图种选择与案例](upgrade/edition-design.md)列出编码、检查标准和证据边界。

原始数据复算默认只读 `data/raw/`、`data/manifest/`、`data/warehouse/`、`data/snapshot/`。加 `-CheckArchive` 实测已登记 BTS ZIP 的 SHA-256、表头和 CRC；加 `-FetchChina` 只补齐允许名单中的公开文件。历史出版与旧版 `-RequireRelease` 审计须在单独工作区使用 `scripts/update-publication.ps1 -Legacy`；技术编译通过不代表课程验收通过。

原始五册的基线统计、文件指纹与图表位置保存在 `data/research/audit/figure-baseline.json`。清理版本历史后，重新测量基线需要另备与表中指纹相符的原始 PDF。当前五册编译、报告校验与网站发布直接读取冻结结果。公开仓库包含 `data/research/`、`data/snapshot/`、`data/manifest/` 和 `data/figure-data/`：即冻结分析表、审计/血缘、结果快照及绘图输入；可直接复核既有分析结果并重新绘图。原始来源文件 `data/raw/` 和逐行仓库 `data/warehouse/` 不公开、不提交。若需从原始航段开始完整重新采集或重建，按清单从各来源另行取得输入；没有这些输入时，不应声称完成了原始数据级复算。

## 编译环境与成果路径

Python 3.11+，依赖见 `requirements.txt`。排版需要 XeLaTeX、ctex、中文字体和 PyMuPDF，图形导出需 `python -m playwright install chromium`。首次构建从 npm 官方注册表缓存固定版本 Three.js，生成站点之后不请求网络。图与编译日志在 `.build/research/editorial/`，`edition-audit.json` 记录每份页数、图表数、图种频次、第五册单栏数、前四册正文扩充量、源表和校样指纹；正式替换另写 `data/research/audit/edition-publication.json`。不同工具或字体版本不保证逐字节相同。

`publication.json`、`pdf-qa.json`、`.build/research/visual-qa/` 和[原版交付索引](upgrade/FINAL_DELIVERY.md)属于旧版流程，不作为当前五份报告的页数或验收记录。

## 补充入口

| 目的 | 命令与说明 |
| --- | --- |
| 复核冻结证据 | `python tests/verify_snapshot.py`；需要当前本地快照、交叉源汇总及 `docs/audit/traceability.json` |
| 模块回归 | `python -m unittest discover -s tests -p test_research.py` |
| 新工作台浏览器检查 | `python tests/verify_workbench.py`；按目录遍历全部交互图和数据视图，检查手机目录、四联诊断在窄屏逐格堆叠、桌面对照、深链接、筛选、CSV 与两幅 3D 图 |
| 历史仪表板 | `python src/build_static.py`；输出 `.build/site/`，旧站的独立检查为 `python tests/verify_web.py` |
| 从上游重新采集 | `scripts/rebuild-results.ps1 -IsolatedRebuild` 会下载并更新输入，只在独立的数据工作区使用；不能作为当前冻结稿的默认复现方式 |

不要手动清空共享的冻结结果、替换快照，或把 `.build/` 当作原始数据备份。原始档案和逐行仓库仅在本地保留；自动发布与删除这些本地输入不属于上述默认工作流。

## 本地 BTS 下载缓存

新版报告、图表与工作台从 `data/research/tables/`、`data/research/audit/` 和 `data/figure-data/` 的冻结结果重建。原始 BTS ZIP 下载副本并不是该出版流程的输入。恢复取证时，按 `data/manifest/acquisition.json` 的产品、月分区和来源重新取得 ZIP，再与 `data/research/audit/archive-verification.json` 对应的 SHA-256 核对；产品重新发布后，若摘要不同不得称作原始冻结副本。没有 ZIP 的机器不能执行原文件 CRC、列头或 SHA-256 的当次复核，也不能直接运行从 ZIP 起步的重建步骤。衍生的 Parquet、其他来源原件和全部冻结结果应继续保留。

## 出版文件与构建目录

`reports/` 集中存放五册正式 PDF 和 Word。前四册正文在 `docs/publication/course-reports/`，第五册正文在 `docs/publication/final-study-body.tex`。网站源码在 `web/edition/`，交互图规格在 `src/research/report_charts.py`。

`.build/course-reports/` 和 `.build/research/editorial/` 保存校样及图件缓存。`.build/workbench/` 是离线站点，`.build/pages/` 是部署包。`python tests/measure_page_density.py` 可以在屏蔽背景后测量 PDF 版心的上下留白，辅助定位需要翻页查看的位置。完成验证及发布后，可清理 `.build/` 中的校样、日志和站点副本。长期保留的文件检查值在 `docs/audit/public-reports.json` 和 `data/research/audit/edition-publication.json`。保存于 `data/` 的冻结结果、原始归档和逐行分区根据用途管理。
