# 实验报告源码

`01.json` 至 `04.json` 是四册的正式文字、摘要、原生表格数据和图注；`course-layout.tex` 统一控制 A4 版心、黑体标题、宋体正文、通栏、分章分页、目录和页码。`figures/` 下的 86 个 SVG 同时用于 PDF 和网页图册。其中 9 幅由核验过的数值或重绘数据生成真正的矢量图；其余 77 幅将来源图 PNG 原样嵌入 SVG，保留原字形和像素，不再用路径描摹伪造矢量文字。PDF 由 SVG 编译；这 77 幅仍受原图分辨率限制，不能无限放大。小部分图使用冻结数据调整图例、坐标或标注，见 `chart-data/`、`heatmap-colors.json` 与 `src/course_chart_details.py`。

在仓库根目录执行：

```powershell
python -m pip install -r requirements.txt
python -m src.course_reports
$env:PYTHONPATH = (Get-Location).Path
python tests/verify_course_reports.py --word-render
```

正式 PDF 与 Word 位于 `reports/`；调试 TeX、分页校样和中间图形只写入 `.build/`。`--public` 仅生成校样，不是另一个发布版本。需安装 XeLaTeX、ctex、宋体、黑体及 Times New Roman、Arial。第 04 册的联合马赛克与期末册共用频数复核后的 SVG；该图的转换需要 Playwright Chromium。`--word-render` 还需要 Windows Microsoft Word 与 pywin32。

本地 PDF/Word 使用根目录 `封面封底/` 中带原有署名信息的四组 PNG，保持原图比例；公开版继续使用 `covers/` 中的脱敏封面，名单不进入 Pages 或 GitHub。Word 正文和表格均为原生可编辑对象；图表逐幅插入独立 PNG/SVG 转出的图片，不把整页 PDF 转成截图。正文自然流动，仅大章节另起页；目录页码由 Word 书签域更新。Word 的分页可能与 TeX 不同。标题用黑体，正文用宋体。修改正文、表格或图注请编辑 JSON，再同时生成 PDF 与 Word。
