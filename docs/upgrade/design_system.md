# 科学可视化与学术出版系统（总设计）

本文件是整个视觉子项目的最高层说明，对应 V01 指令。它不描述某一张图，而描述**所有图与所有页面共同遵守的规则**。五份报告、图表图集、以及后续新增图表都从这里派生。

## 1. 目标与边界

解决的问题不是“图不好看”，而是四类系统性缺陷：

1. **图表种类单一**：原有图集中在折线、柱状与热力图，无法表达分布、尾部、网络与不确定性。
2. **视觉语言不统一**：每个脚本自定义颜色、字号与画布尺寸，同一对象在不同报告中颜色不同。
3. **排版不可读**：旧图按 229 mm 画布绘制后缩放到 162 mm，9 pt 标签实际只有 6.3 pt；部分 PDF 含 Type 3 字体。
4. **不可追溯**：图与源数据、脚本、分母和限制之间没有强制登记关系。

本系统不宣称获得任何期刊认证；它只保证：**图由真实数据生成、按最终物理尺寸设计、字体可嵌入、来源可追溯、问题可复现**。

## 2. 十条硬规则

| 编号 | 规则 | 执行位置 |
|---|---|---|
| R1 | 图是研究证据，不是装饰；无研究问题的图不登记 | `figure_registry.csv` 必填字段 |
| R2 | 每图必须有数据来源、样本量、统计分母、限制 | 图注六字段协议 |
| R3 | 图必须在 162 mm 物理宽度上设计，禁止先大后缩 | `layouts.TEXT_WIDTH_MM` |
| R4 | 图中文字不低于 8.5 pt | `typography.MIN_PT` + QA |
| R5 | 同一研究对象在所有图中颜色一致 | `palettes.SEMANTIC` |
| R6 | 颜色不能是唯一编码，必须配合形状/线型/直接标注 | `plots` 与图注 |
| R7 | 连续量用单色阶，零中心效应用发散色阶，分类用色盲友好色 | `palettes.sequential/diverging/categorical` |
| R8 | 禁止彩虹色、3D 图、装饰性渐变、无意义阴影 | 代码评审 + 视觉审查 |
| R9 | 每图必须能由脚本与源表重新生成 | `figure_registry` 的 script/data/sha256 |
| R10 | 图表通过实际 PDF 渲染检查后才算完成 | `visual_qa.py` + 人工抽查 |

## 3. 系统结构

```text
src/visualization/            设计系统（唯一视觉入口）
  theme.py                    rcParams、画布、坐标轴样式
  palettes.py                 语义色、连续色阶、色盲模拟
  typography.py               字号层级（图与 LaTeX 共用）
  layouts.py                  物理画布模板（mm）
  annotations.py              森林图、区间、直接标注、来源行
  plots.py                    ECDF、岭线、热力图、哑铃、龙卷风等
  export.py                   PDF/SVG/PNG 导出与完整性校验
  registry.py                 图表登记、合并与校验
  fonts.py                    可变字体静态实例化与注册

src/research/figures.py       U01–U24（原有研究图，已迁移新主题）
src/research/figures_extra.py N01–N32（本轮新增图）
src/research/atlas.py         图表图集编译
src/research/publication.py   五份报告编译
src/research/visual_qa.py     字体/版面/图幅自动检查

docs/upgrade/latex/           fonts.tex / styles.tex / typography.tex
docs/upgrade/color_system.md  配色规范
docs/upgrade/typography_system.md 字体规范
docs/upgrade/layout_system.md 版式规范
docs/upgrade/figure_engineering.md 绘图工程
docs/upgrade/pdf_visual_qa.md 自动 + 人工视觉检查
docs/upgrade/final_visual_score.md 评分与差距
```

## 4. 五份报告与图集的共同契约

- 页面：A4，正文区 162 mm，上/下 24 mm，左 25 mm、右 23 mm。
- 字体：中文正文 Noto Serif SC，中文标题 Noto Sans SC，西文 TeX Gyre Termes，数字随图表无衬线字体。
- 图注：图号 + 图题 + 研究问题 + 数据与样本 + 统计口径 + 区间与限制。
- 图表：只从 `docs/figures/` 读取 PDF；历史 F/G 图已从版面隔离，保留为数据血缘。
- 编号：U 系列为原有研究图重建，N 系列为本轮新增；图号跨报告唯一，图集不重复计数。

## 5. 复现命令

```bash
python -m src.research.figures         # U01–U24
python -m src.research.figures_extra   # N01–N32
python -m src.research.publication     # 五份 PDF
python -m src.research.atlas           # 图表图集
python -m src.research.visual_qa       # 自动视觉检查
python tests/test_visualization.py     # 设计系统回归测试
```

## 6. 当前状态（如实）

| 项目 | 状态 |
|---|---|
| 设计系统与绘图模块 | 已建立并用于全部 56 幅新图 |
| 字体静态实例与 PDF 嵌入 | 已验证：无 Type 3、无未嵌入字体 |
| 五份报告重新编译 | 已完成（9/9/18/11/11 页，共 58 页） |
| 图表图集 | 已编译（40 页，56 幅） |
| 图表总量达基线 5 倍（305 项） | **未达到**：现 56 幅 |
| 报告页数达 30/30/30/30/128 | **未达到**：缺口是研究正文 |
| 旧 F/G 图全部重绘 | **未完成**：已从版面隔离，等待按 162 mm 重绘 |

未达标项不得用空白页、重复段落或改色充数；详见 `final_visual_score.md`。
