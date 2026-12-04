# 交付与证据索引

五份航班报告的 PDF / Word 直达链接统一位于[项目首页](../../README.md)。四份实验引用相同图号和冻结快照，期末报告承接并扩展这些证据，不另设数据目录。

| 实验 | 期末证据切入点 | 复核入口 |
| --- | --- | --- |
| 01 采集 | F01 覆盖、F08 来源可用期、历史档案接续 | [采集源码](../../src/acquire.py)与本地来源清单 `data/manifest/` |
| 02 预处理 | F02 筛选、F07 留存、周转边合约 | [清洗源码](../../src/ingest.py)与[方法附录](../supplements/methods.pdf) |
| 03 统计分析 | F03–F06、F09–F18：趋势、机场、承运人、时段及长尾 | [分析源码](../../src/analyze.py)与本地图表源表 `data/figure-data/` |
| 04 数据挖掘 | F25–F32：排序与留出；F33–F40：同预算回放 | [排序诊断](../../src/ranking_diagnostics.py)与[周转回放](../../src/turns.py) |

按[实验要求](lab-requirements.md)及[期末要求](final-requirements.md)，提交日期为 **2026 年 12 月 14 日**。五份报告已填写组员信息。期末分工占比待据实填写，确认后应同步更新 Word 与 PDF。独立 AI 使用报告、最终汇报 PPT 与课程专用数据/代码 ZIP 不属于这五份报告；本轮未制作或代交。原版汇报稿 `docs/baseline/original-briefing.pptx` 仅作本地改稿参考，不能当作现版提交。
