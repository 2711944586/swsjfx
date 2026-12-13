# 学术图表样式（速查）

本文件是速查卡；完整规范见 [总设计](design_system.md)、[配色](color_system.md)、[字体](typography_system.md)、[版式](layout_system.md) 与 [绘图工程](figure_engineering.md)。旧版本中的 166 mm 画布与 `#142B3D` 色板已废止。

- 画布：正文宽 **162 mm**，按最终尺寸绘制，禁止先大后缩。
- 字体：Noto Sans SC（图内文字，静态实例）；图中最小有效文字 **8.5 pt**。
- 颜色：只用 `src/visualization/palettes.py` 的语义键；实际观测 Navy、基线 Gray、模型 Teal、高风险 Red、中间风险 Orange。
- 编码：颜色必须配合形状、线型或直接标注；缺失值不得画成 0，时间断档必须断线。
- 图注：图号 + 图题 + 研究问题 + 数据与样本 + 统计口径 + 区间与限制。
- 导出：PDF（主）、SVG（可编辑）、300 dpi PNG（预览）；`export.save` 自动校验文件头与大小。
- 登记：每图必须有 `data/figure-data/<ID>.csv` 与实际绘图脚本，写入 `figure_registry.csv`。
- 旧图：F/G 系列按 229 mm 绘制且含 Type 3 字体，已从报告版面隔离，不得直接放回。
