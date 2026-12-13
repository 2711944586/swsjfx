# 专业学术配色与视觉编码系统

对应 V03。全部颜色定义在 `src/visualization/palettes.py`，LaTeX 侧在 `docs/upgrade/latex/styles.tex`；任何绘图脚本不得自行定义十六进制颜色。

## 1. 基础色板

| 名称 | HEX | 语义 |
|---|---|---|
| Navy | `#18324A` | 主标题、实际观测、核心研究对象 |
| Blue | `#3978A8` | 主要数据系列、次要观测 |
| Teal | `#168B83` | 风险模型、改善指标、低风险 |
| Orange | `#D99536` | 中间风险、对照组、警示 |
| Red | `#C45B55` | 高风险、严重延误 |
| Purple | `#7566A7` | 情景、反事实、特殊分组 |
| Gray | `#66717D` | 基线、辅助信息 |
| Light Gray | `#E8EDF1` | 网格、背景带 |
| Off White | `#F5F7F8` | 图表底色（通常为白） |

## 2. 语义映射（必须使用语义名，不用色名）

| 语义键 | 色值 | 使用场景 |
|---|---|---|
| `observed` | Navy | 实际观测、主序列 |
| `observed_alt` | Blue | 第二条观测序列 |
| `baseline` | Gray | 按量规则、历史基线 |
| `control` | `#7C93A8` | 对照/安慰剂组 |
| `model` | Teal | 风险模型、优化策略 |
| `forecast` | Purple | 预测、反事实 |
| `high_risk` | Red | 高风险状态、严重延误 |
| `mid_risk` | Orange | 中间风险状态 |
| `low_risk` | Teal | 低风险/改善 |
| `missing` | `#C9D3DA` | 缺失（必须叠加纹理或说明） |
| `invalid` | `#B4BFC8` | 无效记录 |

同一个对象在五份报告中只能使用同一个语义键。例如“按量规则”永远是 `baseline` 灰，不会在某张图里变成蓝色。

## 3. 色阶

- **连续变量**：单色阶 `SEQUENTIAL = #F5F7F8 → #DCE7EF → #A9C4D8 → #6E9BBB → #3978A8 → #1F4E70 → #18324A`。
- **零中心效应**：发散色阶 `DIVERGING = Navy → 浅蓝 → 近白 → 暖沙 → Orange → 砖红`，零值必须落在浅色中心。
- **分类变量**：`CATEGORICAL` 八色，按色盲可分辨顺序排列；超过八类时优先合并或改用小多图，而不是继续加颜色。

## 4. 可访问性实测

系统内置 Viénot–Brettel–Mollon 色盲模拟与 WCAG 对比度计算，`palettes.audit()` 输出：

| 指标 | 数值 | 判断 |
|---|---|---|
| 文本色 `#1F2A33` 对白 | 14.61:1 | 通过（≥ 7） |
| 注释色 `#546473` 对白 | 6.09:1 | 通过（≥ 4.5） |
| 分类色最小对比度 | 2.53:1（Orange） | 仅用于色块/粗线，不用于小字 |
| 红绿混淆（deuteranopia） | 红 `#C45B55` → `#837854`，绿 `#168B83` → `#626A85` | 色相接近，必须配合形状/线型 |

结论与强制措施：

1. 橙色与浅色只用于填充、粗线或带白描边的点，不用于 8.5–9 pt 的文字。
2. 红/绿同时出现的图，必须使用不同标记（圆/方/三角）或实线/虚线，并在图注说明。
3. 缺失值不用“浅色留白”暗示为 0，必须用纹理、灰块或明确的“无本地归档”说明。
4. 每张图的主要颜色不超过 6 种；超过时先检查是否把分类当成了连续量。

## 5. 代码用法

```python
from src.visualization import palettes

ax.plot(x, observed, color=palettes.SEMANTIC["observed"])
ax.plot(x, baseline, color=palettes.SEMANTIC["baseline"], linestyle="--")
ax.scatter(x, y, c=values, cmap=palettes.sequential())
```

## 6. 禁用清单

- 彩虹色 `jet`/`rainbow`；
- 3D 饼图、立体柱状图；
- 深色大面积背景、强烈渐变背景；
- 无统计含义的多色分类；
- 仅靠红/绿区分成功与失败；
- 用颜色编码连续变量却不给色标与单位。

## 7. 检查

`python tests/test_visualization.py` 会验证：语义色唯一、分类色在红绿色盲模拟下可分辨、色阶不含纯红/纯绿、文本色对比度达标。视觉抽查结果见 `pdf_visual_qa.md`。
