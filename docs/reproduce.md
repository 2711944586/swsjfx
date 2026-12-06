# 本地复现

## 前四册实验报告

01–04册从[统一文字、TeX 与 SVG 源码](publication/course-reports/README.md)独立编译：在仓库根目录运行 `python -m src.course_reports`。运行 `python -m src.course_reports --public` 生成移除名单的公开副本，`python -m src.course_site` 构建图册；`python -m src.course_release --push` 更新四册公开下载与网页。以下冻结复算、旧刊登表和交互工作台说明服务期末研究，不用于重新覆盖这四份实验报告。


从项目根目录执行。冻结号 `8c153046166b` 和 Git 提交保留在审计记录中，不编码到交付文件夹或报告文件名。本地课程封面的姓名、学号和班级可放在忽略的 `report-roster.local.json`（每一行依次为三个字符串）；无需这一文件即可使用公开材料。公开版封面不含学生信息。

## 首次克隆

```powershell
python scripts/restore-snapshots.py
```

Git 中的 `data/snapshot/research.json.gz` 和 `scenario-monthly.csv.gz` 是无损压缩副本。脚本用大小和 SHA-256 校验展开结果，不覆盖内容不同的已有文件。更新冻结快照时，压缩副本和 `compressed-snapshots.json` 要同步提交；其余分析和绘图文件无需还原。

五册可编辑的独立 TeX 交付位于 `docs/publication/frozen/`（`01.tex` 至 `05.tex`、公共宏/附录、`charts/` 矢量成品）。在该目录执行 `xelatex 05.tex` 两遍可编译第五册；前四册替换为对应文件名。要更新图的逻辑或数据，修改 `src/research/`、`src/visualization/` 或对应冻结源表，而不是编辑生成的 PDF。

## 主工作流

| 目的 | 命令 | 输入与输出 |
| --- | --- | --- |
| 检查路径、封面和文档链接 | `python tests/verify_layout.py` | 无需下载；加 `--local-data` 核对原始文件及仓库清单 |
| 构建五份新版校样和工作台 | `python -m src.research.edition` | `.build/research/editorial/` 和 `.build/workbench/`；不替换正式 PDF |
| 替换五份正式 PDF | `python -m src.research.edition --publish` | 五份封面、图号、字号、溢版及页面检查通过后写入 `reports/`；已有与源代码一致的矢量图时可加 `--reuse-charts` |
| 单独构建交互工作台 | `python -m src.research.edition --site-only` | 打开 `.build/workbench/index.html` 进入首页，或打开 `workbench.html` 直接浏览五册报告及图表 |
| 从本地冻结输入复算 | `pwsh -NoProfile -File ./scripts/rebuild-research.ps1` | DuckDB 分区复算、推断、模型、缓存边回放、中国归档校验及新版校样 |

将 `.build/workbench/` 整个目录放到静态站点。首页 `index.html` 内嵌字体、机场照片、样式与动画代码，动态视频使用远程地址，离线时显示机场照片。`workbench.html` 读取相对路径下的字体、图表和交互库，支持离线阅读。网站只需要 `assets/` 和 `charts/` 中的绘图数据及前端库，不需要 Python、Shiny 服务或源归档。可选用 `python -m http.server 8790 --bind 127.0.0.1 --directory .build/workbench` 测试 HTTP 访问。历史发布脚本 `scripts/publish-pages.ps1` 只支持 `.build/site/`，不用于新版工作台。

## GitHub Pages

每轮网站修改都在本地验证后发布到 Pages。只改界面、交互或网站资源时，使用：

```powershell
python -m src.research.edition --site-only
python tests/verify_landing.py
python tests/verify_workbench.py
python -m src.research.pages_release --frontend-only --push
```

前端发布沿用已上线的公开 PDF，并校验图表数据与远程版本一致。去掉 `--push` 可以只准备发布包，不更新远程。需要更新研究数据或正式 PDF 时，使用完整流程：

```powershell
python -m src.research.edition --reuse-charts --publish
python -m src.research.pages_release
python -m src.research.pages_release --push
```

第二条生成 `.build/pages/`，不提交网络变更；第三条才用本机已认证的 Git 凭据更新 `2711944586/swsjfx` 的 Pages 源。只写入站点页面、工作台资源、汇总图数据和 `publication/` 下的公开阅读 PDF。公开版封面移除姓名、学号和班级；本地 `reports/` 不受影响。发布前检查五册 PDF 与审计散列，以及前四册均至少 25 页；发布后检查站点清单与关键文件的字节摘要。部署结果记录在 `.build/pages-release.json`。不会推送工作区其他文件或原始数据。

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

基线原 PDF 来自 `src/research/baseline.py` 所指固定 Git 提交。浅克隆需恢复该提交历史，不能以当前 PDF 代替基线。公开仓库包含 `data/research/`、`data/snapshot/`、`data/manifest/` 和 `data/figure-data/`：即冻结分析表、审计/血缘、结果快照及绘图输入；可直接复核既有分析结果并重新绘图。原始来源文件 `data/raw/` 和逐行仓库 `data/warehouse/` 不公开、不提交。若需从原始航段开始完整重新采集或重建，按清单从各来源另行取得输入；没有这些输入时，不应声称完成了原始数据级复算。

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
## 目录清理

交付 PDF 只保存在 `reports/`。校样和可复用矢量图存放于 `.build/research/editorial/`；离线站点为 `.build/workbench/`，带公开 PDF 的部署包为 `.build/pages/`。旧版校样、重复渲染图和临时测试目录不必留在交付树，旧版命令如仍需使用，应重新生成其输出。不要清理 `data/` 或目录清单引用的历史图源。版面复核可运行 `python tests/measure_page_density.py`；工具按统一版心测量正文页底空白，比例仅用于定位需人工复核的页面。
