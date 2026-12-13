# 航班延误与周转缓冲

航班晚到以后，值班人员需要判断下一班还能不能按时起飞，以及有限的人手和周转时间该先用在哪里。项目先用累计晚到分钟定位机场巡查的工作量，再把单位负担和长延误拆到具体时段与航线。确认飞机的接飞关系后，用同期异机参照核查晚点是否随同一架飞机延续。月度审核名单按可观测晚起飞分钟评价，周转时间配置按同等投入下的代理吸收分钟比较。

[交互工作台](https://2711944586.github.io/swsjfx/) · [五册报告图册](https://2711944586.github.io/swsjfx/course-reports.html) · [复现与发布手册](docs/reproduce.md)

## 五册报告

| 册 | PDF | 可编辑 Word | 内容 |
| --- | --- | --- | --- |
| 01 | [采集实验报告](reports/01-商务数据采集实验报告.pdf) | [Word](reports/01-商务数据采集实验报告.docx) | 确定哪些月份和产品可比，从报告量回查来源档案。 |
| 02 | [预处理实验报告](reports/02-商务数据预处理实验报告.pdf) | [Word](reports/02-商务数据预处理实验报告.docx) | 核对到港结局与取消状态，重建同机连接、异机对照及天气样本。 |
| 03 | [统计分析实验报告](reports/03-商务数据统计分析实验报告.pdf) | [Word](reports/03-商务数据统计分析实验报告.docx) | 定位晚到分钟集中的时段和机场，区分班量、单位负担与长尾。 |
| 04 | [挖掘分析实验报告](reports/04-商务数据挖掘分析实验报告.pdf) | [Word](reports/04-商务数据挖掘分析实验报告.docx) | 在相同名额和预算下比较审核排序与缓冲投放。 |
| 05 | [期末研究报告](reports/05-期末研究报告.pdf) | [Word](reports/05-期末研究报告.docx) | 将延误分布、周转对照、名单覆盖和分钟回放接到运营试点。 |

五册按 A4 版心组织，章首另起页。第 05 册正文采用双栏，图在所在栏内居中，附录长表续页重复表头。Word 的文字、标题、目录和表格可直接编辑，图表作为独立对象插入。报告图册有 86 个实验图位，研究工作台有 115 幅交互图，可悬停查看原值、切换系列、比较和导出数据。网页跳图页码随公开版 PDF 更新。公开版使用脱敏封面，署名版在本机编译。

## 项目目录

```text
reports/                      五册正式 PDF 和可编辑 Word
src/                          采集、分析、报告和网站入口
  project_paths.py            仓库根目录及数据、出版和构建路径
  research/                   冻结结果复核、期末报告、工作台和 Pages 发布
  visualization/              图表规格和绘图工具
web/edition/                  首页、图表工作台、静态资源和公开 PDF 页码索引
scripts/                      快照恢复、批量复算及维护入口
tests/                        报告、数据、页面和交互验证
data/
  manifest/                   来源、下载与分区登记
  snapshot/                   汇总快照、场景面板及其压缩副本
  research/tables/            统计、配对、名单与分钟回放的冻结结果
  research/audit/             结果生成记录与散列
  figure-data/                按图号保存的绘图输入
  raw/                        原始归档（本地）
  warehouse/                  逐行 Parquet 分区与周转缓存（本地）
docs/
  publication/course-reports/ 前四册正文、版式和图源
  publication/final-study/    第五册图件登记与匹配
  publication/*.tex           第五册正文、版式及其他出版源码
  figures/                    图号登记对应的可打印图
  china_flight_data/           中国机场年表及资料
  audit/                      结果追溯表和公开文件校验值
  supplements/                补充图册、方法和汇报材料
  data-dictionary.md          数据格式、字段、单位和统计口径
  reproduce.md                构建、验证和发布命令
.build/                       临时校样、渲染、缓存和发布包
```

`封面封底/` 与 `report-roster.local.json` 用于本地署名版。公开校样由 `--public` 另行生成。本地汇报演示稿统一归入 `docs/supplements/`。一次出版结束后，`.build/` 可以清理，下一次构建会重新创建。`reports/` 固定收录 `01-…` 至 `05-…`，同册 PDF 和 Word 使用相同文件名。同一册的文字直接修改对应的 JSON 或 TeX 源，再由构建入口更新两种成品。

## 数据从哪里来

五册共用冻结快照 `8c153046166b`。BTS 报告承运人档案覆盖 1987 年 10 月至 1989 年 12 月、2000 年 1 月至 2026 年 9 月，共 348 个月、183,494,601 条航段报告。营销承运人、T-100、FAA 和 NOAA 资料按共同月份、市场或机场核验。中国民航数据按官方机场年度口径汇总。

| 路径 | 内容与查找方式 |
| --- | --- |
| `data/raw/` | 本地来源归档及外部输入，按来源组织。下载清单和地址在 `data/manifest/`。 |
| `data/warehouse/` | 本地逐行 Parquet 航段和周转缓存。按月读取，复算时保留来源月。 |
| `data/manifest/` | 下载回执、表头、行数、散列及外部资料清单。从月或数据产品回查源包。 |
| `data/snapshot/` | 汇总快照和月度场景面板。`research.json.gz` 与 `scenario-monthly.csv.gz` 是随仓库共享的压缩副本，恢复脚本校验后生成同名解压文件。 |
| `data/research/tables/` | 报告使用的冻结分析表。`month-metrics.csv` 查月度状态和延误，`turn-effects.csv` 查同机与异机估计，`model-month.csv` 和 `model-effects.csv` 查名单覆盖，`replay-pairs.csv` 和 `replay-capacity-rebuilt.csv` 查预算与容量。 |
| `data/research/audit/` | 数据版本、表级血缘、统计设计及复算记录。`scan.json` 记录快照标识，`lineage.json` 记录来源及文件关联。 |
| `data/figure-data/`、`docs/figures/` | 逐图绘图数据和可打印图。按图号找同名数据和图件。 |
| `docs/china_flight_data/` | 中国机场年表及对应来源资料。 |
| `docs/audit/` | 图表登记、结果追溯表和公开报告校验值。 |

CSV 使用 UTF-8 和表头，Parquet 保存字段类型。比率、百分点、分钟和每百投入分钟各有单位。完整字段定义、缺失值约定、读取示例及表级统计口径见[数据集格式与字段说明](docs/data-dictionary.md)。公开仓库提供冻结汇总、绘图数据和审计。原始归档、逐行分区、本地封面和署名配置保存在工作机。

## 从图表追到分析结果

在工作台按册或按图号找到图表，可以直接查看绘图数值。需要回算时，从 `docs/audit/` 的追溯登记和 `data/figure-data/` 查到源表，再用 `data/research/audit/lineage.json` 核对该表的输入。月度延误追到 `month-metrics.csv`，同机与异机的率差追到 `turn-effects.csv`，审核名单追到 `model-month.csv`。时间投入及容量的结果在 `replay-pairs.csv` 和 `replay-capacity-rebuilt.csv`。分析入口按以下路径定位。


| 环节 | 脚本与入口 |
| --- | --- |
| 项目路径 | `src/project_paths.py` 定义数据、出版源码、交付和临时目录，脚本从仓库根目录解析路径。 |
| 取得和入库 | `src/acquire.py`、`src/ingest.py` 处理 BTS 月包和航段分区。`src/marketing.py`、`src/t100.py`、`src/faa.py`、`src/opsnet.py`、`src/weather.py` 处理相应外部资料。 |
| 航段统计和同机周转 | `src/analyze.py` 计算互斥结局、时序和场景汇总。`src/turns.py` 用尾号、时序和机场重建周转，并在合格边内回放配置。 |
| 研究复算 | `src/research/scan.py` 核对分区、复算月表。`estimate.py` 负责分层估计和时间块重采样，`model.py` 负责滞后特征、固定名额和留出评价，`replay.py` 从缓存周转复核等预算及容量结果。`scripts/rebuild-research.ps1` 按依赖顺序执行。 |
| 01–04 出版 | `docs/publication/course-reports/01.json` 至 `04.json` 保存段落、图表与章节顺序。`course-layout.tex` 和 `figures/` 提供排版和图源。`src/course_reports.py` 生成 PDF，并调用 `src/course_word.py` 生成 Word。 |
| 05 出版 | `docs/publication/final-study-body.tex` 是正文和双语摘要，`editorial-study.tex` 定义版式。`docs/publication/final-study/` 保存五册的图件匹配。`src/research/final_study.py` 组装正文、附录和图件，`fixed_word.py` 将同一稿件写成原生 Word。 |
| 交互网站 | `web/edition/` 保存工作台、首页和静态资源。`src/research/edition.py` 组装场景和图表，`src/course_pdf_index.py` 从公开 PDF 生成页码索引。浏览器运行交互图，可静态托管。 |
| 验收与发布 | `tests/verify_course_reports.py`、`tests/verify_final_study.py` 校验报告与 Word 校样，`tests/verify_landing.py`、`tests/verify_workbench.py` 校验站点。`src/research/pages_release.py` 按允许名单生成发布包、提交并验证线上文件。 |
| 生成件 | `.build/` 存放 TeX 日志、图件缓存、Word 渲染、公开校样和站点发布包。正式本机成品在 `reports/`。 |

## 本机编译

在仓库根目录执行。前四册和期末报告使用 XeLaTeX。Word 渲染验证使用已安装的桌面 Word。字体、封面路径、依赖和按册构建命令见[复现与发布手册](docs/reproduce.md)。

```powershell
python -m pip install -r requirements.txt
python scripts/restore-snapshots.py
python -m src.course_reports
python -m src.research.final_study --publish
python -m src.research.edition --site-only
```

工作台入口为 `.build/workbench/index.html`。从冻结表复核报告只需共享数据。重新扫描全部航段或重建周转时，再根据清单恢复本地归档和分区。五册公开版和工作台同时更新时，按[完整发布流程](docs/reproduce.md#github-pages)生成脱敏校样、重建跳图页码并核对线上散列。
