# 期末研究源码

期末研究的底稿是 [`final-study-body.tex`](../final-study-body.tex)、[`editorial-study.tex`](../editorial-study.tex) 和 `src/research/` 中依据冻结源表构建的附录、引用与图表。第 05 册保留八章、原有五个附录和复算表。新稿有助于澄清的数据核查顺序、天气组的比较方式以及正式试验前的检查已纳入正文，未用其较短的正文替换原稿。

`artwork.json` 将收到的 86 个图件及其输入摘要对应到 [`course-reports/figures/`](../course-reports/figures/) 的正式 SVG。沿用经过核对的同源矢量图，包括已校正的天气图、标签、图例和坐标。正文六幅图和阶段图是一致的样本、分母与统计量，见 `src/research/final_study.py` 的 `REPLACE`。附录“阶段研究图证”收录其余 80 幅：即使相关，也不把不同编排、窗口或分析口径当作同一幅证据图。网页图册覆盖全部图件，工作台保留原来的交互编码、筛选、对照和导出。

```powershell
python scripts/restore-snapshots.py
python -m src.research.final_study --publish
$env:PYTHONPATH = (Get-Location).Path
python tests/verify_final_study.py --word-render
python -m src.research.edition --site-only
python tests/verify_course_site.py --site .build/workbench
```

`--reuse-charts` 可复用同一冻结输入预先生成的本地工作台图件；`--word-render` 需安装 Microsoft Word 与 pywin32。完整的 TeX 校样输出在 `.build/research/editorial/`。两份正式文件在 `reports/`，PDF 由 XeLaTeX 生成，Word 逐页嵌入 PNG 以固定分页和字体。供网页下载的字节与本地成品相同。新增封面封底从同名期末设计配对；发布件不保留名单，原始图片仍仅保存在本地。源码包和附带的 Word/PDF 是比对材料，不是发布输入，不随仓库提交。
