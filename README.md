# 航班延误传播与周转缓冲配置

《商务数据分析与应用》期末项目。当前交付是研究大纲，采集、分析、AI 接入和网页尚未实施。

## 路径约定

| 路径 | 用途 |
| --- | --- |
| [`docs/outline.tex`](docs/outline.tex) | 唯一的大纲源码，直接在原文件修改 |
| [`docs/outline.pdf`](docs/outline.pdf) | 本机生成的阅读版，不提交 Git |
| [`scripts/build-outline.ps1`](scripts/build-outline.ps1) | 编译大纲 |
| `src/`、`web/`、`tests/` | 分析与数据处理代码、网页代码、测试；实施时再建 |
| `data/manifest/`、`data/raw/`、`data/warehouse/` | 本地采集清单、原始数据、处理后数据；不提交 Git |
| `artifacts/` | 生成的图表、模型、网页发布包和课程提交包；不提交 Git |

课程模板和基础要求留在期末作业原位置，不纳入此项目仓库。保留一套固定文件名；文档修改历史由 Git 保存，不另存带版本号的副本。

## 编译大纲

需要 PowerShell 和可调用的 XeLaTeX（含 `ctex` 及中文字体）。在项目根目录运行：

```powershell
pwsh -NoProfile -File ./scripts/build-outline.ps1
```

脚本编译两遍，成功后覆盖 `docs/outline.pdf`。原始、清洗、样本和聚合数据均放 `data/` 或 `artifacts/`，不得强制加入 Git；课程要求的数据和代码压缩包从本地单独制作和提交。
