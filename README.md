# 航班延误传播与周转缓冲配置

《商务数据分析与应用》课程项目。实验一至四分别记录采集、预处理、统计分析和数据挖掘；期末报告把四个阶段合并，扩展了同机传播、排序留出与缓冲回放。五份报告共同使用快照 **`8c153046166b`**，数据冻结至 2026 年 9 月。

## 五份报告

五份报告均在 [`reports/`](reports/) 下，使用中文文件名，按 `01` 至 `05` 排序。同一编号的 PDF 和 Word 是同一份报告的两种格式。组员信息已填写；期末报告的分工占比待小组确认。

| 编号 | 报告 | PDF | Word |
| :-- | :-- | :-- | :-- |
| 01 | 商务数据采集 | [打开](reports/01-商务数据采集实验报告.pdf) | [打开](reports/01-商务数据采集实验报告.docx) |
| 02 | 商务数据预处理 | [打开](reports/02-商务数据预处理实验报告.pdf) | [打开](reports/02-商务数据预处理实验报告.docx) |
| 03 | 商务数据统计分析 | [打开](reports/03-商务数据统计分析实验报告.pdf) | [打开](reports/03-商务数据统计分析实验报告.docx) |
| 04 | 商务数据挖掘分析 | [打开](reports/04-商务数据挖掘分析实验报告.pdf) | [打开](reports/04-商务数据挖掘分析实验报告.docx) |
| 05 | 期末研究报告 | [打开](reports/05-期末研究报告.pdf) | [打开](reports/05-期末研究报告.docx) |

[课程提交清单与四个阶段的证据索引](docs/course/submission.md) · [图集](docs/supplements/figure-atlas.pdf) · [方法附录](docs/supplements/methods.pdf)

## 目录架构

```text
README.md          先读此页：五份报告、目录和运行命令
reports/           仅课程五份报告，各有 PDF 和 Word
data/              本地输入，不进 Git；数据字典为 data-dictionary.xlsx
  raw/             下载的原始档案
  warehouse/       清洗后的逐行或工作数据
  manifest/        来源、相对路径、SHA-256、逐月审计
  snapshot/        唯一冻结聚合证据（报告和仪表板共用）
  figure-data/     按图号组织的绘图源表，如 F09.csv
docs/
  course/          教师要求、模板与提交状态
  publication/     大纲和期末报告／附册的 LaTeX 源码
  figures/         图表 PDF、PNG、SVG；compact/ 为单栏变体
  supplements/    图集、执行摘要、方法附录和质量报告
  audit/           图号登记；要求追踪表和发布清单留在本地
  baseline/        本地原版审计参考，不是提交版
src/               采集、分析、报告和仪表板生成代码
web/               仪表板的源 HTML 和交互脚本
scripts/           PowerShell 工作流
tests/             路径、快照、图表与浏览器验收
.build/            按需生成的站点、结果包和校样；可删，不是项目副本
```

依赖顺序：`data/raw/ → data/warehouse/ → data/snapshot/ → reports/`。绘图源表和图形分开保存，以图号对应；路径、口径与缺证状态见 [图表登记](docs/audit/figure-registry.json)。`data/snapshot/` 是本地复核输入，[报告](reports/) 是阅读与提交产物；仪表板所需的自包含副本只在 `.build/site/` 生成。

## 复现入口

在当前项目根目录运行。Git 仓库保留代码、报告和成品图，不含 `data/`（包括冻结快照和图表源表）、结果包或预生成站点。无数据克隆可阅读报告并运行前两条命令；其余步骤需要本地冻结输入。已有环境可跳过依赖安装：

```powershell
python -m pip install -r requirements.txt
python tests/verify_layout.py              # 五组文件、封面、链接和图号；无需下载数据
python tests/verify_snapshot.py            # 核对冻结快照与发布结果
pwsh -NoProfile -File ./scripts/update-publication.ps1   # 由现有快照和图表重建五份报告
python src/build_static.py                 # 生成 .build/site/index.html，生成后双击打开
python src/package.py                      # 生成 .build/flight-results.zip
```

[完整复现说明](docs/reproduce.md)区分出版重建、离线仪表板和逐行分析，列出工具和外部数据要求。聚合 ZIP 不含原始航班行，不能代替课程要求的数据与代码提交包。
