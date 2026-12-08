# 期末研究源码

期末研究的底稿是 [`final-study-body.tex`](../final-study-body.tex)、[`editorial-study.tex`](../editorial-study.tex) 和 `src/research/` 中依据冻结源表构建的附录、引用与图表。第 05 册保留八章、原有五个附录和复算表。新稿有助于澄清的数据核查顺序、天气组的比较方式以及正式试验前的检查已纳入正文，未用其较短的正文替换原稿。

`artwork.json` 将收到的 86 幅图及其输入摘要对应到 [`course-reports/figures/`](../course-reports/figures/) 的正式 SVG。按 [`matches.json`](matches.json) 将其中 67 幅直接纳入期末正文，即使新图采用不同的视觉表达，也不再保留相近的旧图。原预算热图中独有的“风险减按量”数值保留为原生表格。未被正文主图覆盖的 15 幅图按主题插在对应段落后，标为“补充图”；内容重复的旧图不再放入附录。正文采用双栏流式排版。图在所属栏内居中，图注靠栏首排版并随图分页。普通二维统计图在坐标和标记对比度允许时透出页底，使用底色编码的图保留图底。主图与补充图从冻结结果导出单栏 SVG，经 Chromium 生成矢量 PDF 片段，封面、封底和内页背景使用原图。

```powershell
python scripts/restore-snapshots.py
python -m src.research.final_study --publish
$env:PYTHONPATH = (Get-Location).Path
python tests/verify_final_study.py --word-render
```

编译需要 Playwright Chromium 保留中文轴标签。已有同快照与同图样版本的单栏 SVG 和 PDF 时，可用 `--reuse-charts`。`--word-render` 需安装 Microsoft Word 与 pywin32。校样输出到 `.build/research/editorial/`；`--publish` 替换 `reports/` 中的正式 PDF 和 Word，不发布网站。Word 的正文、标题、目录和表格均可编辑，图表逐幅插入，并非页面截图。

本地成品保留 `封面封底/` 中的原始封面、封底和浅蓝背景。用 `--public` 构建 Pages 脱敏封面版；该选项不覆盖本地署名版。
