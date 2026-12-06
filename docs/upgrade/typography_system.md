# 字体系统、字号层级与文字排版

对应 V04。字体不是“声明一个名字”，而是必须验证**实际存在、实际实例、实际嵌入**。

## 1. 字体栈

| 角色 | 字体 | 来源 | 用途 |
|---|---|---|---|
| 中文正文 | Noto Serif SC（Regular/Bold 静态实例） | 系统可变字体，经 fontTools 实例化 | 报告正文、图注、表格 |
| 中文标题 | Noto Sans SC（Regular/Bold 静态实例） | 同上 | 章节标题、图表标题、页眉 |
| 西文正文 | TeX Gyre Termes | TeX 发行版（`texgyretermes-regular.otf`） | 英文正文、数字、单位 |
| 图表文字 | Noto Sans SC（静态实例） | 同上 | 坐标轴、刻度、图例、直接标注 |
| 数学 | Computer Modern / `dejavusans` mathtext | TeX / Matplotlib | 公式与符号 |

### 为什么必须实例化

系统里的 `NotoSerifSC-VF.ttf`、`NotoSansSC-VF.ttf` 是可变字体：

- XeTeX 直接调用时会选中默认实例 **ExtraLight/Thin**，正文发虚；
- Matplotlib PDF 后端嵌入可变字体时直接报错：`ValueError: invalid value 458752`（StyleFlags 无法写入）。

`src/visualization/fonts.py` 用 fontTools 的 `instantiateVariableFont` 生成 Regular(400) 与 Bold(700) 静态 TTF，缓存于 `.build/visualization/fonts/`，记录源文件 SHA-256，并同时供 Matplotlib 与 LaTeX 使用。字体文件可重新生成，不进入 Git。

## 2. 字号层级（最终印刷尺寸）

| 内容 | 字号 / 行距 | 代码 |
|---|---|---|
| 报告主标题 | 25 / 33 pt | `FlightTitle` |
| 一级标题 | 19 / 25 pt | `typography.tex` |
| 二级标题 | 15 / 20 pt | 同上 |
| 三级标题 | 12.5 / 17 pt | 同上 |
| 正文 | 10.5 / 13.65 pt（1.30 倍） | `\AtBeginDocument` |
| 表格 | 9.0 / 12.2 pt | `\AtBeginEnvironment{tabular}` |
| 图注 | 9.0 / 12.6 pt | `captionsetup` |
| 坐标轴标签 | 9.5 / 13 pt | `typography.SCALE` |
| 刻度/图例 | 8.8 / 12 pt | 同上 |
| 图中注释 | 8.5 / 11.5 pt | 同上，硬下限 8.5 |
| 页眉页脚 | 8.8 / 11.5 pt | `styles.tex` |

不允许通过整体缩小字号解决版面拥挤；优先重排图表与页面。

## 3. 段落与混排

- 首行缩进 2 字符；段前 0.36em；行距 1.30。
- 中英文之间不手工加空格，由 xeCJK 处理；数字与单位之间用窄空格 `\,`。
- 公式变量首次出现必须解释；公式编号统一右对齐；长公式用 `align` 换行。
- 标点：中文正文用全角标点，英文与数字用半角；图注中的问号后不再补句号（见 `\Evidence` 宏）。
- 表格数字使用 `siunitx` 的 `S` 列或右对齐；百分比统一一位小数。

## 4. 实际验证证据

编译后用 `pdffonts` 检查（最近一次构建）：

```text
NotoSansSC-Bold        CID TrueType  Identity-H  emb=yes  sub=yes  uni=yes
NotoSansSC-Regular     CID TrueType  Identity-H  emb=yes  sub=yes  uni=yes
NotoSerifSC-Regular    CID TrueType  Identity-H  emb=yes  sub=yes  uni=yes
NotoSerifSC-Bold       CID TrueType  Identity-H  emb=yes  sub=yes  uni=yes
TeXGyreTermes-Regular  CID Type 0C   Identity-H  emb=yes  sub=yes  uni=yes
```

结论：五份报告与图集均为 **0 个 Type 3 字体、0 个未嵌入字体**；图中最小有效文字 8.5 pt（`pdf_visual_qa.md`）。

## 5. 已知限制

- Noto Serif SC 没有真正的斜体。中文强调使用字重或颜色，禁止对中文使用 `\textit`（会触发字形回退）。
- 图表内文字使用无衬线体（Noto Sans SC），正文使用衬线体；这是有意的“图表—正文”分工，不是字体混乱。
- 字体子集化后不同机器的字节哈希可能不同；本项目的可复现性以源表哈希与脚本为准，不以 PDF 字节完全一致为准。

## 6. 复现

```bash
python -m src.research.publication   # 生成 font-config.tex 并编译
pdffonts reports/03-*.pdf           # 检查嵌入
python -m src.research.visual_qa    # 检查最小字号与 Type 3
```
