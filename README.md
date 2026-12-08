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

五册采用同一 A4 版心和浅色背景，大章另起页。第 05 册正文双栏排版，94 幅正文图和 15 幅补充图均在所属栏内居中，图注随图排版。普通柱图、折线及散点图按图面条件透出浅色页底，热图和地图保留底色。第 05 册的附录使用紧凑表格，长表在续页重复表头。Word 附录采用通栏排版。Word 保留可编辑的正文、标题、自动目录及原生表格，图表以独立图片对象插入。图册的 86 幅实验原图各有交互入口，工作台共 115 幅，可悬停查看数值、筛选、比较和导出数据。报告跳图页码随公开 PDF 重新生成。第五册的 15 幅补充图可以按章在工作台查阅，图表来源处可跳到对应 PDF 页。本机五册保留原封面署名，线上下载使用脱敏封面。

## 文件各放在哪里

| 路径 | 用途 |
| --- | --- |
| `reports/` | 本机五册 PDF 与配套 Word。公开版单独使用脱敏封面构建。 |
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

前四册的重建、字体、Word 版式和校验方法见[实验报告源码](docs/publication/course-reports/README.md)。研究工作台的交互数据另需恢复冻结快照并安装 `requirements.txt`；五册报告和工作台一起更新时，按[完整发布流程](docs/reproduce.md)构建并验收脱敏校样，再发布到 Pages。

原始 BTS/FAA/天气档案及逐行 `data/warehouse/` 分区不纳入公开仓库；冻结的分析表、审计、结果快照和全部绘图输入则随仓库共享。克隆后可直接复核报告、结果和图表；若需从原始航段重新执行完整采集/清洗流程，须按来源说明另行取得相应输入。图号、来源与字典详见[新版图表设计](docs/upgrade/edition-design.md)、[图形与实拍来源](docs/upgrade/edition-design-sources.md)和[数据字典](docs/upgrade/02_data_inventory.md)。
