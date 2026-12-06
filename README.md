# 航班延误与周转缓冲

[在线阅读与交互图表](https://2711944586.github.io/swsjfx/) · [本地复现与发布](docs/reproduce.md)

这项研究先定位晚到分钟集中在哪里，再用异机对照检查同机前后序的额外关联，最后在固定名额和等分钟预算下比较排序与配置规则。五册共用冻结快照 `8c153046166b`：截至 2026 年 9 月，含 348 个可读 BTS 报告月、183,494,601 条航段报告。样本不补齐缺年；回放比较的是代理吸收，不是实际节省的分钟。

## 五册报告

| 册 | PDF | 本册回答的问题 |
| --- | --- | --- |
| 01 | [商务数据采集实验报告](reports/01-商务数据采集实验报告.pdf) | 取得了哪些档案；两个来源能比到什么程度？ |
| 02 | [商务数据预处理实验报告](reports/02-商务数据预处理实验报告.pdf) | 哪些记录进入到港率、衔接和天气的不同分母？ |
| 03 | [商务数据统计分析实验报告](reports/03-商务数据统计分析实验报告.pdf) | 延误何时、何地聚集；改用单位负担或尾部阈值后有什么变化？ |
| 04 | [商务数据挖掘分析实验报告](reports/04-商务数据挖掘分析实验报告.pdf) | 相同名额或分钟预算下，风险规则比按量和均匀规则多获得什么？ |
| 05 | [期末研究报告](reports/05-期末研究报告.pdf) | 八章综合论证与五组附录，共 136 页、94 幅图、107 张表。附录保留重点分组账和逐月复算结果，次级分组按代表性案例精简。 |

五册现为 27、27、33、30、136 页，共 253 页，保留 176 幅刊登图（册间共用图号可能重复），表格精简至 205 张。完整冻结源表仍可用于复核。

在线版采用统一的墨蓝与青绿界面、中文无衬线字体、机场影像和宽屏图表布局，可以从一章的结论跳到对应图表，切换图形和源表、悬停读数、固定第二幅图并列比较、导出 CSV。两张三维曲面可旋转，也有平面读数。机场实景收录七个机场的八张影像（含丹佛同址建设前后），照片各自链接原始出处，不作为统计证据。公开 PDF 移除了本地课程封面的学生信息，正文分析不变。

## 文件各放在哪里

| 路径 | 用途 |
| --- | --- |
| `reports/` | 五册正式 PDF；根目录参考 PDF 不属于交付或部署。 |
| `docs/publication/` | 期末稿、共享模板和专题正文；`frozen/` 含可独立编译的五册 TeX 及冻结矢量图。 |
| `src/research/`、`src/project_paths.py` | 冻结结果复算、报告和站点构建、发布、统一路径。 |
| `web/edition/` | 当前工作台的前端与实拍素材。 |
| `data/research/`、`data/snapshot/`、`data/manifest/` | 冻结分析结果、快照、血缘和审计；随项目共享。 |
| `data/figure-data/`、`docs/figures/` | 绘图输入、图表与图源；随项目共享，可直接复核和修改。 |
| `scripts/`、`tests/` | 构建入口与验收。生成件集中到 `.build/`。 |

## 构建与核对

```powershell
python scripts/restore-snapshots.py
python tests/verify_layout.py
python -m src.research.edition --site-only
python -m src.research.edition --reuse-charts --publish
python tests/verify_workbench.py
```

首次克隆后，先运行恢复命令，逐字节还原两个以 gzip 分发的大快照（不需要 Git LFS）。再安装 `requirements.txt`；PDF 编译另需 XeLaTeX。没有现成矢量图时，去掉 `--reuse-charts`。本地预览打开 `.build/workbench/index.html`（全屏首页），或 `.build/workbench/workbench.html`（交互研究工作台）；只有 `python -m src.research.pages_release --push` 才更新 GitHub Pages。详细命令、冻结数据恢复和历史工具的用途见[复现说明](docs/reproduce.md)。

原始 BTS/FAA/天气档案及逐行 `data/warehouse/` 分区不纳入公开仓库；冻结的分析表、审计、结果快照和全部绘图输入则随仓库共享。克隆后可直接复核报告、结果和图表；若需从原始航段重新执行完整采集/清洗流程，须按来源说明另行取得相应输入。根目录带个人学号/姓名的课程参考 PDF 也不属于项目交付，不会公开。图号、来源与字典详见[新版图表设计](docs/upgrade/edition-design.md)、[图形与实拍来源](docs/upgrade/edition-design-sources.md)和[数据字典](docs/upgrade/02_data_inventory.md)。
