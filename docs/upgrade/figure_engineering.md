# 图表工程：统一生成、登记与复现

对应 V06 与 V07 的执行部分。目标不是“多画几张图”，而是让每一幅图都能被重新生成、追溯和审查。

## 1. 模块分层

```text
src/visualization/
  theme.py          rcParams、画布、坐标轴样式
  palettes.py       语义色与色阶（唯一颜色来源）
  typography.py     字号层级（图与 LaTeX 共用）
  layouts.py        物理画布模板（162 mm 基准）
  annotations.py    森林图、区间、直接标注、来源行
  plots.py          ECDF、岭线、热力图、哑铃、龙卷风、平行坐标等
  export.py         PDF/SVG/PNG 导出 + 文件头/大小/SHA-256 校验
  registry.py       图表登记、按图号合并、字段与指纹校验
  fonts.py          可变字体静态实例化
```

绘图脚本只允许：

```python
from src.visualization import export, palettes, plots, theme

with plt.rc_context(theme.rcparams()):
    fig = plt.figure(figsize=layouts.size("single"), layout="constrained")
    ...
    export.save(fig, FIGURES, "N01")
```

禁止在脚本中写死颜色、字号、figsize 或 `plt.savefig`。

## 2. 导出与校验

`export.save` 对每个产物做硬校验：

| 检查 | 规则 |
|---|---|
| PDF | 文件头 `%PDF-`，≥ 1 KB |
| SVG | 含 `<svg`，≥ 512 B |
| PNG | ≥ 4 KB，300 dpi |
| 字体 | `pdf.fonttype=42`，`svg.fonttype='none'` |
| 哈希 | 每个文件记录 SHA-256，写入登记表 |

任何一项失败会抛错，不会静默产出一张坏图。

## 3. 图表登记

`docs/upgrade/figure_registry.csv` 每行一幅图，必填：

`figure_id, report_id, title, question, role, source, data_snapshot, dataset, sample, denominator, uncertainty, limitation, script, data, source_sha256, pdf, svg`

规则：

- 图号唯一；跨报告复用只登记一次。
- `data` 指向 `data/figure-data/<ID>.csv`，是**实际绘制的行**，不是原始大表。
- `source_sha256` 必须与当前源表一致；重绘图后自动更新。
- 文件缺失、指纹不一致、必填为空都会使登记失败。

登记由 `figures.py` 与 `figures_extra.py` 各自写入，`registry.write` 按 `figure_id` 合并，避免重跑一个系列删掉另一个系列。

## 4. 本轮图表资产

| 系列 | 数量 | 内容 | 脚本 |
|---|---:|---|---|
| U01–U24 | 24 | 覆盖、质量、时间、分布、空间、网络、传播、模型、配置、中国 | `src/research/figures.py` |
| N01–N32 | 32 | 覆盖日历、字段质量、漏斗、状态构成、周转、控制图、季节子序列、日历热力图、滚动统计、CUSUM、ECDF、岭线、分位趋势、平均超额、机场四象限、取消—晚到、度分布、中心性—风险、OD 矩阵、网络主干、泛化热力图、分类诊断、预算曲线、龙卷风、平行坐标、Regret、容量矩阵、中国哑铃/结构 | `src/research/figures_extra.py` |
| 合计 | **56** | 全部 162 mm、Noto Sans SC、无 Type 3 | — |

历史 F01–F48 与 G 补图仍保留在 `docs/figures/`，但不进入报告版面：它们按 229 mm 绘制并含 Type 3 字体，缩放到正文宽度后仅约 6.3 pt。重绘计划见 `final_visual_score.md`。

## 5. 复现链

```text
data/raw → src/ingest.py → data/warehouse → src/research/scan.py
        → data/research/tables/*.parquet|csv
        → figures.py / figures_extra.py → docs/figures/*.pdf|svg|png
        → data/figure-data/*.csv + figure_registry.csv
        → publication.py / atlas.py → PDF
        → visual_qa.py → pdf_visual_qa.md
```

命令：

```bash
python -m src.research.figures
python -m src.research.figures_extra
python -m src.research.publication
python -m src.research.atlas
python -m src.research.visual_qa
python tests/test_visualization.py
```

## 6. 大数据绘图规则

- 上亿行不直接散点：使用聚合、Hexbin、二维密度、分位数抽样或栅格化。
- 加权分布图必须显式传权重（`arrivals`），不能用行数代替航班数。
- 时间轴遇缺档（1990–1999）必须断开，不得用直线跨接。
- 极端值不得为了美观删除；如影响比例尺，另设尾部图并注明。
- 每幅图的聚合方式写在图注的“统计口径”中。

## 7. 测试

`tests/test_visualization.py` 覆盖：语义色唯一性、红绿色盲可分性、无彩虹色阶、字号下限、A4 宽度与模板尺寸。图幅/字体/字号的成品检查由 `visual_qa.py` 完成。
