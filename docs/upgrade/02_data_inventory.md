# 数据资产、字典和血缘

文件级清单 `data/research/audit/asset-map.json`，字段类型、行数与 SHA-256 `data/research/audit/dataset-versions.json`，事实视图字段 `data/research/audit/fact-schema.json`。实际每月行数见 `data/research/tables/month-metrics.csv`；归档状态、长度和历史指纹见 `data/research/audit/acquisition-inventory.json`。

|资产|文件、粒度与覆盖|可用性|
|---|---|---|
|BTS Reporting|`data/raw/reporting` 与 `data/warehouse/reporting`，1987-10–1989-12；2000-01–2026-09|348 月，183,494,601 条；主事实层|
|BTS Marketing|`data/raw/marketing`，2018-01–2026-09；105 月档|主要用于品牌、承运人口径比较；不可与报告版相加；清洗覆盖不等于归档覆盖|
|ASA|`data/manifest/legacy.json` 历史回执，1990-01–1999-12 非重叠月份|保留已有历史派生统计；原档并非全部常驻，不能作为同机证据|
|FAA、T-100、OPSNET|各自清单和 `data/snapshot/{faa,t100,opsnet}.json`|机场登机、航段运输、设施运行报告；不可当作逐班延误|
|NOAA GHCNh/ISD|`data/raw/noaa`、`data/manifest/noaa.json` 与 `data/warehouse/noaa.parquet`|站点时间粒度、质量层与匹配另记；267,362 个机场小时汇总格|
|周转边缓存|`data/warehouse/turns/`，2024-01–2026-09|11,795,416 条满足现有资格的边；含先序到港、后序起飞延误和计划周转。未保留机尾与全部实际周转值|
|中国资料|`data/raw/china/`，2025 年|官方文章、机场工作簿、效率报告；国家/机场聚合独立归档|

|分析集|主键或分层|典型用途|
|---|---|---|
|`airport-month.parquet`|到港机场 ID × 月；102,296 行|到港量、状态、尾部|
|`carrier-month.parquet`|DOT 报告承运人 ID × 月|不把更换代码误作新公司|
|`route-month.parquet`|起点 ID × 终点 ID × 月；1,525,488 行|流量、延误分钟、有向网络|
|`airport-carrier-month.parquet`|到港机场 × 承运人 × 月；464,563 行|结构分解的基础格|
|`weekday-hour.parquet`|月 × ISO 星期 × 始发机场当地计划小时|只进入可解释时钟的记录|
|`delay-frequency.parquet`|年 × 有效到港延误分钟；38,780 行|精确经验分布、尾部、分位数|
|`turn-airport-month.parquet`、`turn-week-strata.parquet`|合格边；机场月或运营周分层|周转留存；天气分层；同异机配对|
|`scenario-month.parquet`|始发机场 × 承运人 × 四小时格 × 月|连续分钟场景；沿用冻结逐场景表|
|`replay-rebuilt.csv`、`replay-capacity-rebuilt.csv`|测试月 × 同一预算或容量 × 策略 × 效率|由缓存边重跑；代理吸收，不含真实收益|

## 关键字段口径

`flight_id` 是原分区年月与物理行号。`origin_airport_id`、`destination_airport_id`、`reporting_carrier_id` 使用 BTS 业务代码而非显示名；`aircraft_type` 未知保留空。`quality_status` 区分非法状态、冲突、取消、备降、有效正常到港和正常状态但缺到港延误。`arrivals` 只包括**有有限延误值的正常到港**，`late15`、`late60`、`late180` 的分母均为 `arrivals`；`cancellations` 除以 `records`。`tail_missing`、`bad_dep_clock` 等可以重叠，不与互斥状态混算。

```text
BTS ZIP + acquisition.json -> ingest.py + audit.json -> 月分区 Parquet
  -> src.research.scan / assets -> 质量、时间、机场、承运人、网络与延误表
  -> src.research.estimate -> 估计/诊断表 -> 图号源表 -> claim_registry.csv -> 报告
  -> turns.py 现存匹配缓存 -> src.research.replay -> 配平回放与容量场景
冻结场景月表 -> src.research.model -> 时间和分组留出 -> Top-K 与覆盖差
CAAC 公开文章与附件 -> src.research.china -> 独立聚合表 -> 中国章节
```

453 个已登记 BTS ZIP 已重验 SHA/CRC，原始外部数据仍需按来源单独验证。未知项包括全字段缺失和质量细分、业务重复的定义、真实到港/起飞 UTC 全量键。禁止以技术行号无重复代替业务去重率。
