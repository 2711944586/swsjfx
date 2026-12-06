# 实验报告源码

`01.json` 至 `04.json` 是四册的正式文字、摘要、原生表格数据和图注；`course-layout.tex` 统一控制 A4 版心、黑体标题、宋体正文、双栏、目录和页码。`figures/` 下的 86 个 SVG 同时用于刊登和网页图册；TeX 构建时先将 SVG 转成矢量 PDF 片段，不栅格化统计图。无原始数值的图按提供图形的可见几何矢量化，不从像素逆推精确数值。小部分图使用冻结数据调整图例、坐标或标注，见 `chart-data/`、`heatmap-colors.json` 与 `src/course_chart_details.py`。

在仓库根目录执行：

```powershell
python -m pip install -r requirements.txt
python -m src.course_reports
python -m src.course_reports --public
python -m src.course_site
$env:PYTHONPATH = (Get-Location).Path
python tests/verify_course_reports.py --word-render
```

本地报告在 `reports/`；公开件在 `.build/course-reports/public/`，调试 TeX、分页校样和中间图形也只写入 `.build/`。需安装 XeLaTeX、ctex、宋体、黑体及 Times New Roman、Arial。`--word-render` 还需要 Windows Microsoft Word 与 pywin32。

本地构建优先使用根目录 `封面封底/` 中经核对的四对原图。公开构建始终使用 `covers/` 中移除了名单的封面；不得将本地带名单的成品或原始封面直接放入公开 Git 分支。Word 是固定版式：每页使用从 XeLaTeX 成品生成的高分辨率 PNG，以锁定分页、字体和缩进。修改正文、表格或图注请编辑 JSON，再同时生成 PDF 与 Word。
