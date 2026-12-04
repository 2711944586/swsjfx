# 复现说明

当前发布快照：`8c153046166b`。默认从冻结输入重建，不下载、不改研究数字。五份成品报告采用中文文件名，工程目录和编译源文件保留英文。报告持续重建时使用 `src/report_cover.py` 中的组员信息。

Git 克隆不含 `data/`，可直接阅读报告并运行无数据检查；要重建冻结版报告或仪表板，需从获授权的本地副本恢复 `data/snapshot/`、`data/figure-data/` 和 `data/manifest/`。不需要把这些目录加入 Git。

| 目的 | 在项目根目录运行 | 输入与输出 |
| --- | --- | --- |
| 无数据检查 | `python tests/verify_layout.py` | 检查五份报告、封面、链接和图号，不依赖本地数据 |
| 证据一致性 | `python tests/verify_snapshot.py` | 需本地冻结输入与 `docs/audit/traceability.json`（可由 `python src/traceability.py` 生成）；无需生成网站 |
| 本地文件齐备性 | `python tests/verify_layout.py --local-data` | 核对清单里的本地原始与仓库路径、原始归档大小 |
| 只重建实验 Word 和 PDF | `python src/experiments.py` | 读取 `data/snapshot/`、`docs/figures/`；写 `reports/01-*` 至 `04-*` |
| 出版重建 | `pwsh -NoProfile -File ./scripts/update-publication.ps1` | 由冻结数据与既有图形重建五份报告和附册；不取原始数据 |
| 同时重画图表 | 在出版命令后加 `-RebuildFigures` | 部分图位使用本地逐行仓库；缺相应数据会标明不可得，不用替代数值 |
| 离线仪表板 | `python src/build_static.py` | 打开生成的 `.build/site/index.html`，不必联网或启动服务 |
| 仪表板验证 | `python tests/verify_snapshot.py --site` 和 `python tests/verify_web.py` | 需先构建站点；测试文件输出在 `.build/qa/` |
| 聚合复现包 | `python src/package.py` | 生成 `.build/flight-results.zip`，自动校验文件指纹；解包后可重建站点，不带预生成副本 |
| 大纲 | `pwsh -NoProfile -File ./scripts/build-outline.ps1` | `docs/publication/outline.tex` → `docs/supplements/outline.pdf` |

Python 3.11+；用 `python -m pip install -r requirements.txt` 准备依赖。期末 PDF 使用 XeLaTeX、`ctex`、Times New Roman 和可用中文字体。实验 PDF 从 Word 经 LibreOffice 转出；若 `soffice` 不在 `PATH` 中，可给 `src/experiments.py` 传 `--soffice` 或设置 `SOFFICE`。浏览器测试需要 Edge 或 Playwright Chromium。不同工具或字体版本可能改变版面或文件哈希；复现口径以快照、源表和数值验收为准，不保证逐字节相同。

## 逐行复算

`pwsh -NoProfile -File ./scripts/rebuild-results.ps1` 运行下载、清洗、分析与验收。该流程可能访问 BTS、ASA、NOAA、FAA 等源站，耗时且会更新本地快照；上游改版或缺档时不保证重现原冻结版。历史补档并非全部常驻本地，访问前检查网络和磁盘空间，不要并行运行写入同一采集清单的采集任务。`data/manifest/` 只记录路径和指纹，不代替航班行。外部 `--reuse` 数据若不在项目内，仍依赖其显式指定位置。

正式交付文件的字节数和 SHA-256 见本地 `docs/audit/release-manifest.json`，可用 `python src/package.py --manifest-only` 更新。只查看或验证时不要删除 `data/`；`.build/` 可重建。原始数据仅在满足全量验收、签收与课程提交条件后才可清理。
