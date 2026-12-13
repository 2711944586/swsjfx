# 研究升级成果索引（校样，非正式发布）

## 1. 五份报告

| 报告 | 页数 / 门槛 | 字节 | 嵌入图号 | Type 3 | 未嵌入 | 栅格对象 | 最小字号 | 编译 |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| [01 采集](../../reports/01-商务数据采集实验报告.pdf) | 9 / 30 | 295,626 | 7 | 0 | 0 | 1 | 8.50 | 通过 |
| [02 预处理](../../reports/02-商务数据预处理实验报告.pdf) | 9 / 30 | 289,553 | 7 | 0 | 0 | 1 | 8.50 | 通过 |
| [03 统计](../../reports/03-商务数据统计分析实验报告.pdf) | 18 / 30 | 673,542 | 20 | 0 | 0 | 4 | 8.50 | 通过 |
| [04 挖掘](../../reports/04-商务数据挖掘分析实验报告.pdf) | 11 / 30 | 362,888 | 12 | 0 | 0 | 2 | 8.50 | 通过 |
| [05 综合](../../reports/05-期末研究报告.pdf) | 11 / 128 | 409,065 | 8 | 0 | 0 | 0 | 8.50 | 通过 |

五份 PDF 使用同一套 `docs/upgrade/latex/` 模板：A4、162 mm 正文区、Noto Serif/Sans SC 静态实例、TeX Gyre Termes 西文、9 pt 图注、六字段协议。

## 2. 图表系统

- **56 幅登记图**：U01–U24（原有图重建）+ N01–N32（新增），全部 162 mm 宽、无 Type 3、图中最小有效文字 8.5 pt。
- **图集**：[`figure-atlas.pdf`](figure-atlas.pdf)（40 页），按报告分组，含登记目录、视觉规范摘要、图表选择矩阵与全部图注。
- **登记表**：[`figure_registry.csv`](figure_registry.csv)；源表 `data/figure-data/`；脚本 `src/research/figures.py`、`figures_extra.py`。
- **设计系统**：`src/visualization/`（theme / palettes / typography / layouts / annotations / plots / export / registry / fonts）。
- **规范文档**：[总设计](design_system.md)、[配色](color_system.md)、[字体](typography_system.md)、[版式](layout_system.md)、[绘图工程](figure_engineering.md)。

## 3. 质量检查

| 检查 | 结果 | 证据 |
|---|---|---|
| Type 3 字体 | 0 | `pdffonts`，见 [视觉检查](pdf_visual_qa.md) |
| 未嵌入字体 | 0 | 同上 |
| 图中最小有效字号 | 8.5 pt | 56/56 图通过 |
| 图幅宽度 | 162 ± 2 mm | 56/56 图通过 |
| 近空白页 / 越界 | 0 / 0 | 页面渲染指标 |
| 图表登记完整性 | 56/56，无缺失文件 | `registry.validate` |
| 设计系统测试 | 8/8 通过 | `tests/test_visualization.py` |

## 4. 尚未达标

| 项 | 目标 | 当前 |
|---|---|---|
| 报告页数 | 30/30/30/30/128 | 9/9/18/11/11 |
| 独立有效图表 | ≥ 305 | 56 |
| 旧图 F01–F48 重绘 | 全部 | 已隔离，未重绘 |
| 中国逐航班比较 | 授权逐班数据 | 仅公开聚合 |
| 地图行政边界 | 真实边界 | 经纬度散点（U11） |

缺口是研究内容与数据授权，不是排版参数。不得用空白页、重复段落或换色图补齐。

## 5. 位置索引

| 内容 | 位置 |
|---|---|
| 研究模块（采集、处理、建模、绘图、出版、QA） | `src/research/`、`src/visualization/` |
| 分析表与字段 | `data/research/tables/`、`data/research/audit/` |
| 图表 PDF/SVG/PNG 与源表 | `docs/figures/`、`data/figure-data/` |
| 图表登记与结论登记 | `docs/upgrade/figure_registry.csv`、`claim_registry.csv` |
| 设计规范 | `docs/upgrade/design_system.md` 等 |
| 视觉审查与评分 | `pdf_visual_qa.md`、`visual_review.md`、`final_visual_score.md` |
| 复现 | `docs/reproduce.md` |
