# 航班延误与周转缓冲

[在线阅读与交互图表](https://2711944586.github.io/swsjfx/) · [实验图册](https://2711944586.github.io/swsjfx/course-reports.html) · [本地复现与发布](docs/reproduce.md)

这项研究先定位晚到分钟集中在哪里，再用异机对照检查同机前后序的额外关联，最后在固定名额和等分钟预算下比较排序与配置规则。五册共用冻结快照 `8c153046166b`：截至 2026 年 9 月，含 348 个可读 BTS 报告月、183,494,601 条航段报告。样本不补齐缺年；回放比较的是代理吸收，不是实际节省的分钟。

## 五册报告

| 册 | PDF | Word | 本册回答的问题 |
| --- | --- | --- | --- |
| 01 | [商务数据采集实验报告](reports/01-商务数据采集实验报告.pdf) | [下载](reports/01-商务数据采集实验报告.docx) | 取得了哪些档案；两个来源能比到什么程度？ |
| 02 | [商务数据预处理实验报告](reports/02-商务数据预处理实验报告.pdf) | [下载](reports/02-商务数据预处理实验报告.docx) | 哪些记录进入到港率、衔接和天气的不同分母？ |
| 03 | [商务数据统计分析实验报告](reports/03-商务数据统计分析实验报告.pdf) | [下载](reports/03-商务数据统计分析实验报告.docx) | 延误何时、何地聚集；改用单位负担或尾部阈值后有什么变化？ |
| 04 | [商务数据挖掘分析实验报告](reports/04-商务数据挖掘分析实验报告.pdf) | [下载](reports/04-商务数据挖掘分析实验报告.docx) | 相同名额或分钟预算下，风险规则比按量和均匀规则多获得什么？ |
| 05 | [期末研究报告](reports/05-期末研究报告.pdf) | [下载](reports/05-期末研究报告.docx) | 八章正文与五个附录；从时序、空间、同机周转、留出排序到等预算回放给出可复核证据。 |

五册页数以各 PDF 成品为准；05 册沿用浅色背景与双栏正文，大章另起页，图表单栏嵌入并配完整说明，章节内部按正文顺序自然流动。对应的交互图 E14–E18 分别链接五册中的指定图证；图表在 Plotly 工作台中可悬停、筛查和查看证据来源。本地前四册 PDF/Word 使用根目录 `封面封底/` 中保留署名信息的原图，公开网站与发布版使用脱敏封面；本地成品勿直接上传公开站点。

## 文件各放在哪里

| 路径 | 用途 |
| --- | --- |
| `reports/` | 本机五册 PDF 与配套 Word；前四册保留原封面署名，发布版另由脱敏校样构建。原个人课程参考 PDF 已移出项目，不属于交付或部署。 |
| `docs/publication/` | `course-reports/` 为前四册的文字、XeLaTeX 模板和 SVG；其余目录服务期末稿与历史冻结复算。 |
| `src/research/`、`src/project_paths.py` | 冻结结果复算、报告和站点构建、发布、统一路径。 |
| `web/edition/` | 当前工作台的前端与实拍素材。 |
| `data/research/`、`data/snapshot/`、`data/manifest/` | 冻结分析结果、快照、血缘和审计；随项目共享。字段、类型、单位和读取方式见[数据格式说明](docs/data-dictionary.md)。 |
| `data/figure-data/`、`docs/figures/` | 绘图输入、图表与图源；随项目共享，可直接复核和修改。 |
| `scripts/`、`tests/` | 构建入口与验收。生成件集中到 `.build/`。 |

## 构建与核对

```powershell
python scripts/restore-snapshots.py
python -m src.course_reports
python -m src.research.final_study --publish
python -m src.research.edition --site-only
```

前四册的重建、字体、Word 版式和校验方法见[实验报告源码](docs/publication/course-reports/README.md)。研究工作台的交互数据另需恢复冻结快照并安装 `requirements.txt`；`src.research.edition` 只负责期末稿的正式替换，不会覆盖四份实验报告。五册报告与图册可使用 `python -m src.course_release --push` 同步到远程，不替换已发布的冻结交互数据。

原始 BTS/FAA/天气档案及逐行 `data/warehouse/` 分区不纳入公开仓库；冻结的分析表、审计、结果快照和全部绘图输入则随仓库共享。克隆后可直接复核报告、结果和图表；若需从原始航段重新执行完整采集/清洗流程，须按来源说明另行取得相应输入。根目录带个人学号/姓名的课程参考 PDF 也不属于项目交付，不会公开。图号、来源与字典详见[新版图表设计](docs/upgrade/edition-design.md)、[图形与实拍来源](docs/upgrade/edition-design-sources.md)和[数据字典](docs/upgrade/02_data_inventory.md)。
