# 实验报告源码

`01.json` 至 `04.json` 是四册的正式文字、摘要、原生表格数据和图注；`course-layout.tex` 统一控制 A4 版心、黑体标题、宋体正文、通栏、分章分页、目录和页码。`figures/` 下的 86 个 SVG 同时用于刊登和网页图册；TeX 构建时先将 SVG 转成矢量 PDF 片段，不栅格化统计图。无原始数值的图按提供图形的可见几何矢量化，不从像素逆推精确数值。小部分图使用冻结数据调整图例、坐标或标注，见 `chart-data/`、`heatmap-colors.json` 与 `src/course_chart_details.py`。

在仓库根目录执行：

```powershell
python -m pip install -r requirements.txt
python -m src.course_reports
$env:PYTHONPATH = (Get-Location).Path
python tests/verify_course_reports.py --word-render
```

正式 PDF 与 Word 位于 `reports/`；调试 TeX、分页校样和中间图形只写入 `.build/`。`--public` 仅生成校样，不是另一个发布版本。需安装 XeLaTeX、ctex、宋体、黑体及 Times New Roman、Arial。第 04 册的联合马赛克与期末册共用频数复核后的 SVG；该图的转换需要 Playwright Chromium。`--word-render` 还需要 Windows Microsoft Word 与 pywin32。

本地和公开仓库均使用 `covers/` 中无名单的封面、封底。根目录封面原图不进入发布流程。Word 是可编辑版本：标题和正文使用原生段落样式，数据表为 Word 表格，图表逐幅插入；只有原封面、封底及独立图表是图片，不把整页 PDF 转成截图。章节和图表按 PDF 的页序排版；目录链接指向 Word 内部书签。Word 的渲染引擎与 TeX 不同，字距和段落高度可能略有差异。修改正文、表格或图注请编辑 JSON，再同时生成 PDF 与 Word。
