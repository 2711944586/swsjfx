# 数据集格式与字段说明

本项目的冻结数据是分析、报告和工作台使用的派生输入。原始航段与逐行数仓另存为本地材料，不属于公开冻结结果。

## 通用格式与读取

- **CSV**：UTF-8、逗号分隔、首行字段名；文本读取时指定 `encoding="utf-8-sig"`，按 RFC 风格引号处理逗号和换行。空单元格表示缺失或不适用，不得自动当作 0。数值字段保存为十进制字符；日期用 ISO 8601 格式。
- **Parquet**：Apache Parquet 列式文件，schema 随文件保存；下方列出 PyArrow 读取的精确字段和类型。按需读取列可减少内存。
- **JSON**：UTF-8 对象或数组；嵌套键保持原层级，清单是来源、版本和质量记录，不等于航班逐行明细。
- **压缩快照**：`.json.gz` 与 `.csv.gz` 用 gzip 解压后再按相应 JSON/CSV 规则读取；快照 ID、覆盖范围及完整性摘要以 `data/manifest/` 和 `data/research/audit/` 为准。
- **绘图输入**：`data/figure-data/Fnn.csv` 是编号稳定的制图输入；首行列名及推断类型列于下方。图表登记表与 `docs/audit/traceability.csv` 记录图号、来源和生成对应关系。
- **类型约定**：`int32/int64` 为整数计数或来源键，`double` 为双精度数值，`string` 为文本/分类键，`date32` 为日期。整数键只用于连接数据，不能作度量值。CSV 列类型根据当前冻结文件由 Arrow 推断，遇到空值时整数列可能提升为浮点；这是存储表现，不改变该列的业务定义。
- **单位和分母**：`records`、`arrivals`、`late15/60/180`、`cancellations`、`diversions` 为航段次数；`late_minutes`、`minutes` 及 `*_min` 为分钟。`*_pct` 是以 0–100 数值表示的百分率（如 22.31 表示 22.31%）；`*_pp` 是百分点差值。`coverage`、`prevalence` 等不带 `_pct` 的比例字段按 0–1 比例存放，仍应核对具体分析口径。

## 冻结分析表：`data/research/tables/`

Parquet 的字段类型来自文件 schema；CSV 类型由冻结内容推断。字段顺序与原始列名保持一致。键的组合共同确定一行的统计对象，不能把不同粒度的表直接纵向拼接。

### `airport-carrier-month.parquet` — Parquet

`month` (string), `airport_id` (int32), `carrier` (int32), `airport` (string), `code` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64), `tail_missing` (int64)

### `airport-day.parquet` — Parquet

`day` (date32[day]), `airport_id` (int32), `airport` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64)

### `airport-month.parquet` — Parquet

`month` (string), `airport_id` (int32), `airport` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64), `tail_missing` (int64), `arrival_missing` (int64)

### `airport-risk.csv` — CSV

`airport_id` (int64), `airport` (string), `weeks` (int64), `records` (double), `arrivals` (double), `late15` (double), `late60` (double), `late180` (double), `cancellations` (double), `late_minutes` (double), `arr15_pct` (double), `canc_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `minutes_per_report` (double), `risk_shrunk_pct` (double), `diff_pp` (double), `lo` (double), `hi` (double), `p` (double), `draws` (int64), `p_bh` (double), `p_by` (double)

### `calendar-effects.csv` — CSV

`event` (string), `offset` (int64), `years` (int64), `arrivals` (int64), `effect_pp` (double), `lo` (double), `hi` (double), `p` (double), `draws` (int64), `p_holm` (double)

### `calendar-pairs.csv` — CSV

`year` (int64), `event` (string), `offset` (int64), `observations` (int64), `control_arrivals` (int64), `exposed` (int64), `unexposed` (int64), `arrivals_diff_pp` (double)

### `carrier-common-support.csv` — CSV

`month` (string), `airport_id` (int64), `carrier` (int64), `code` (string), `arrivals` (int64), `late15` (int64), `weight` (int64), `weighted_late` (double)

### `carrier-month.parquet` — Parquet

`month` (string), `carrier` (int32), `code` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64)

### `carrier-standardized.csv` — CSV

`carrier` (int64), `code` (string), `arrivals` (int64), `full_arrivals` (int64), `airport_months` (int64), `time_months` (int64), `observed_full_pct` (double), `observed_common_pct` (double), `standardized_pct` (double), `diff_pp` (double), `lo` (double), `hi` (double), `draws` (int64)

### `china-airports-2025.csv` — CSV

`airport_name` (string), `passenger_rank` (int64), `source_sheet_row` (int64), `passengers_2025` (int64), `passengers_2024_as_reported` (int64), `cargo_tonnes_2025` (double), `movements_2025` (int64)

### `delay-buckets.csv` — CSV

`year` (int64), `bucket` (string), `arrivals` (int64)

### `delay-frequency.parquet` — Parquet

`year` (int64), `arrival_minutes` (double), `arrivals` (int64)

### `delay-moments.csv` — CSV

`year` (int64), `arrivals` (int64), `mean` (double), `sd` (double), `skewness` (double), `excess_kurtosis` (double), `max_delay_min` (double), `p50` (double), `p75` (double), `p90` (double), `p95` (double), `p99` (double), `p999` (double)

### `model-classification.csv` — CSV

`domain` (string), `rule` (string), `threshold_minutes` (double), `n` (int64), `positives` (int64), `prevalence` (double), `ap` (double), `roc_auc` (double), `brier` (double)

### `model-diagnostics.csv` — CSV

`month` (string), `daypart` (int64), `n` (int64), `mae` (double), `actual` (double), `predicted` (double), `domain` (string), `rule` (string)

### `model-effects.csv` — CSV

`domain` (string), `fraction` (double), `rule` (string), `months` (int64), `delta_pp` (double), `lo_pp` (double), `hi_pp` (double), `win_months` (int64)

### `model-month.csv` — CSV

`domain` (string), `month` (string), `rule` (string), `fraction` (double), `issued` (int64), `selected` (int64), `observed` (int64), `selected_observed` (int64), `total_minutes` (double), `captured_minutes` (double), `coverage` (double), `unresolved_pct` (double)

### `model-pr.csv` — CSV

`domain` (string), `rule` (string), `precision` (double), `recall` (double), `probability_threshold` (double)

### `model-regression.csv` — CSV

`domain` (string), `rule` (string), `n` (int64), `mae` (double), `rmse` (double), `r2` (double)

### `model-reliability.csv` — CSV

`bin` (int64), `n` (int64), `mean_score` (double), `observed_rate` (double), `domain` (string), `rule` (string)

### `month-metrics.csv` — CSV

`month` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64), `wrong_month` (int64), `bad_status` (int64), `status_conflict` (int64), `arrival_missing` (int64), `tail_missing` (int64), `bad_dep_clock` (int64), `missing_ids` (int64), `early` (int64), `exactly_on_time` (int64), `minor_delay` (int64), `dual_observed` (int64), `recovered` (int64), `worsened` (int64), `originally_late` (int64), `signed_average_min` (double), `date` (date32[day]), `arr15_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `cancel_pct` (double), `recovery_pct` (double), `tail_missing_pct` (double), `p50` (double), `p90` (double), `p95` (double), `p99` (double), `per_record_min` (double), `p99_minus_p50` (double)

### `monthly-audit.parquet` — Parquet

`partition_month` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64), `wrong_month` (int64), `bad_status` (int64), `status_conflict` (int64), `arrival_missing` (int64), `tail_missing` (int64), `bad_dep_clock` (int64), `missing_ids` (int64), `early` (int64), `exactly_on_time` (int64), `minor_delay` (int64), `dual_observed` (int64), `recovered` (int64), `worsened` (int64), `originally_late` (int64), `signed_average_min` (double), `arrival_quantiles_min` (list<element: float>)

### `network-nodes.csv` — CSV

`year` (int64), `airport_id` (int64), `iata` (string), `in_degree` (int64), `out_degree` (int64), `in_records` (int64), `out_records` (int64), `pagerank` (double), `betweenness` (double), `community` (int64)

### `network-year.csv` — CSV

`year` (int64), `nodes` (int64), `edges` (int64), `records` (int64), `observed_records` (int64), `density` (double), `reciprocity` (double), `largest_component` (int64), `route_volume_hhi` (double), `route_delay_gini` (double)

### `noaa-airport-hour.parquet` — Parquet

`iata` (string), `hour_utc` (timestamp[us]), `quality_tier` (string), `observations` (int64), `mean_wind_ms` (double), `minimum_visibility_m` (double)

### `replay-capacity-rebuilt.csv` — CSV

`month` (string), `cap_pct` (int64), `efficiency` (double), `strategy` (string), `eligible` (int64), `capacity_blocks` (int64), `requested` (int64), `inserted` (int64), `proxy` (double), `max_unit_blocks` (int64), `spent_pct` (double), `proxy_per_100` (double)

### `replay-effects.csv` — CSV

`budget` (int64), `efficiency` (double), `contrast` (string), `months` (int64), `effect` (double), `lo` (double), `hi` (double), `negative_months` (int64), `min` (double), `max` (double)

### `replay-pairs.csv` — CSV

`month` (string), `budget_per_100` (int64), `efficiency` (double), `risk` (double), `uniform` (double), `volume` (double), `risk_vs_uniform` (double), `risk_vs_volume` (double), `oracle_proxy` (double), `risk_regret` (double), `uniform_regret` (double), `volume_regret` (double)

### `replay-rebuilt.csv` — CSV

`month` (string), `budget_per_100` (int64), `efficiency` (double), `strategy` (string), `eligible` (int64), `inserted` (int64), `proxy` (double), `proxy_per_100` (double)

### `replay-scenarios.csv` — CSV

`month` (string), `budget_per_100` (int64), `strategy` (string), `efficiency` (double), `eligible` (int64), `inserted` (int64), `proxy` (double), `proxy_per_100` (double)

### `route-month.parquet` — Parquet

`month` (string), `origin` (int32), `dest` (int32), `origin_code` (string), `dest_code` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64)

### `route-year.parquet` — Parquet

`year` (int64), `origin` (int32), `dest` (int32), `origin_code` (string), `dest_code` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64)

### `scenario-month.parquet` — Parquet

`month` (string), `airport_id` (int64), `airport` (string), `carrier` (int64), `daypart` (int64), `flights` (int64), `valid` (int64), `late` (int64), `minutes` (double)

### `stl-arrival.csv` — CSV

`date` (date32[day]), `n` (int64), `observed` (double), `trend` (double), `seasonal` (double), `residual` (double)

### `turn-airport-month.parquet` — Parquet

`month` (string), `airport` (int32), `iata` (string), `edges` (int64), `paired` (int64), `mean_gap_min` (double), `short_edges` (int64), `prior_late` (int64), `subsequent_late` (int64)

### `turn-effects.csv` — CSV

`design` (string), `stratum` (string), `contrast` (string), `edges` (int64), `weeks` (int64), `effect_pp` (double), `lo` (double), `hi` (double), `draws` (int64)

### `turn-week-strata.parquet` — Parquet

`operating_week` (date32[day]), `iata` (string), `daypart` (int32), `gap_band` (string), `weather_band` (string), `weather_quality_tier` (string), `edges` (int64), `paired` (int64), `prior_ok` (int64), `prior_late` (int64), `same_ok` (int64), `same_late` (int64), `other_ok` (int64), `other_late` (int64)

### `weather-matching.csv` — CSV

`iata` (string), `weather_band` (string), `edges` (int64), `paired` (int64)

### `weekday-hour.parquet` — Parquet

`year` (int64), `month` (int64), `weekday` (int64), `hour` (int32), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (double), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64)

## 图表输入：`data/figure-data/`

`Fnn.csv` 编号与图表登记表相互对应，不表示页码；CSV 单元格式遵循通用规则。字段类型按冻结文件推断。

- `F01.csv`：`month` (string), `year` (int64), `month_no` (int64), `status` (string)
- `F02.csv`：`阶段` (string), `记录数` (int64)
- `F03.csv`：`month` (string), `records` (int64), `arrivals` (int64), `arrivals_late` (int64), `cancellations` (int64)
- `F04.csv`：`year` (int64), `month_no` (int64), `arrivals` (int64), `late` (int64), `rate` (double)
- `F05.csv`：`month` (string), `full_n` (int64), `fixed_n` (int64), `full_index` (double), `fixed_index` (double), `fixed_dot_ids` (string)
- `F06.csv`：`year_a` (int64), `year_b` (int64), `months` (string), `common_carrier_months` (int64), `arrivals_a` (int64), `arrivals_b` (int64), `raw_diff_pp` (double), `standardized_pp` (double), `mix_pp` (double)
- `F07.csv`：`tier` (int64), `month` (string), `records` (int64), `edges` (int64), `no_tail` (int64), `clock_scope` (int64), `time_failed` (int64), `cancelled` (int64), `diverted` (int64), `other` (int64)
- `F08.csv`：`来源` (string), `月` (string), `口径` (string)
- `F09.csv`：`airport` (string), `flights` (int64), `arrivals` (int64), `late` (int64), `minutes` (double), `rate` (double), `minutes_per_flight` (double), `volume_cut` (double), `rate_cut` (double), `unit_cut` (double)
- `F10.csv`：`tier` (int64), `delay` (double), `flights` (int64)
- `F11.csv`：`carrier` (int64), `month` (string), `valid` (int64), `late` (int64), `rate` (double)
- `F12.csv`：`dow` (int64), `daypart` (int64), `departures` (int64), `late` (int64), `late_minutes` (double), `rate` (double)
- `F13.csv`：`airport` (string), `arrivals` (int64), `late` (int64), `rate` (double), `lower` (double), `upper` (double), `reference_percent` (double)
- `F14.csv`：`year_a` (int64), `year_b` (int64), `months` (string), `common_carrier_months` (int64), `arrivals_a` (int64), `arrivals_b` (int64), `raw_diff_pp` (double), `standardized_pp` (double), `mix_pp` (double)
- `F15.csv`：`airport` (string), `p50` (double), `p90` (double), `p95` (double), `tail_gap` (double)
- `F16.csv`：`airport` (string), `minutes` (double), `arrivals` (int64), `late` (int64), `rate` (double), `rank_total` (double), `rank_rate` (double)
- `F17.csv`：`inbound` (string), `outbound` (string), `edges` (int64), `conditional` (double)
- `F18.csv`：`flights` (int64), `origin` (string), `destination` (string), `late` (int64), `minutes` (double), `o_lon` (double), `o_lat` (double), `d_lon` (double), `d_lat` (double)
- `F19.csv`：`iata` (string), `prior_delay` (double), `dep_delay` (double), `gap` (int64), `inbound_origin` (int64), `outbound_dest` (int64), `placebo` (double)
- `F20.csv`：`inbound` (string), `outbound` (string), `edges` (int64)
- `F21.csv`：`k` (int64), `paired_hours` (int64), `event_n` (int64), `event_late` (int64), `control_n` (int64), `control_late` (int64)
- `F22.csv`：`slack` (string), `prior_delay` (double), `dep_delay` (double), `edges` (int64)
- `F23.csv`：`band` (string), `edges` (int64), `weeks` (int64), `same_delta_pp` (double), `other_delta_pp` (double), `excess_pp` (double), `ci_pp` (string), `domain` (string)
- `F24.csv`：`month` (string), `kind` (string), `chain_edges` (int64), `chains` (int64), `window_excluded_records` (int64)
- `F25.csv`：`特征` (string), `可用时点` (string), `是否进入主排序` (string)
- `F26.csv`：`domain` (string), `training_rows` (int64), `scope` (string), `model_minus_volume_pp` (double), `aligned_minus_volume_pp` (double)
- `F27.csv`：`rule` (string), `recall` (double), `precision` (double), `n` (int64), `prevalence` (double), `threshold` (double), `average_precision` (double)
- `F28.csv`：`month` (string), `rule` (string), `fraction` (double), `k` (int64), `candidates` (int64), `minutes` (double), `coverage` (double)
- `F29.csv`：`rule` (string), `bin` (int64), `n` (int64), `predicted` (double), `actual` (double), `brier` (double)
- `F30.csv`：`size` (string), `daypart` (int64), `observations` (int64), `mae` (double)
- `F31.csv`：`month` (string), `variant` (string), `coverage` (double), `candidates` (int64), `difference_pp` (double)
- `F32.csv`：`domain` (string), `months` (int64), `mean_pct` (double), `ci_low_pct` (double), `ci_high_pct` (double)
- `F33.csv`：`budget_per_100` (int64), `efficiency` (double), `strategy` (string), `months` (int64), `proxy_per_100_difference` (double), `paired_month_ci` (string), `label` (string), `baseline` (string)
- `F34.csv`：`budget_per_100` (int64), `strategy` (string), `efficiency` (double), `proxy_per_100` (double)
- `F35.csv`：`cap_pct` (int64), `efficiency` (double), `proxy` (double), `inserted` (int64), `per_100` (double), `delta` (double)
- `F36.csv`：`strategy` (string), `50` (double), `100` (double), `200` (double)
- `F37.csv`：`strategy` (string), `regret` (double)
- `F38.csv`：`strategy` (string), `月数` (int64), `入选比例` (double)
- `F39.csv`：`strategy` (string), `efficiency` (double), `proxy_per_100` (double)
- `F40.csv`：`budget_per_100` (int64), `strategy` (string), `投入` (double), `合格机会` (double), `使用率` (double)
- `F41.csv`：`类别` (string), `记录数` (int64)
- `F42.csv`：`month` (string), `common_pairs` (int64), `t100_only_pairs` (int64), `reporting_only_pairs` (int64), `bts_common` (double), `t100_common` (double), `bts_all` (int64), `t100_all` (double), `absolute_departure_difference` (double), `correlation` (double)
- `F43.csv`：`airport` (string), `metric` (string), `difference` (double), `pairs` (int64)
- `F44.csv`：`airport` (string), `airport_name` (string), `boardings` (int64), `prior_reported` (int64), `arrivals` (int64), `late` (int64), `minutes` (double), `boardings_rank` (int64), `minutes_rank` (int64), `arrival_late_pct` (double), `year` (int64)
- `F45.csv`：`event_id` (int64), `event_type` (string), `lat` (double), `lon` (double), `utc` (timestamp[s, tz=UTC]), `airport` (string), `km` (double), `airport_lat` (double), `airport_lon` (double)
- `F46.csv`：`来源对照` (string), `支持量` (int64), `单位` (string), `核验口径` (string), `取得对照` (bool)
- `F47.csv`：`状态` (string)
- `F48.csv`：`strategy` (string), `cap_pct` (int64), `efficiency` (double), `requested_rate` (double), `efficiency_proxy` (double), `max_share` (double), `regret` (double)
- `G01.csv`：`airport` (string), `arrivals` (int64), `late` (int64), `minutes` (double), `airport_share` (double), `cum_minutes_share` (double)
- `G02.csv`：`month` (string), `airport_id` (int64), `airport` (string), `flights` (int64), `cancelled` (int64), `diverted` (int64), `ambiguous_status` (int64), `arrivals` (int64), `late` (int64), `minutes` (double), `late_60` (int64), `rate` (double)
- `G03.csv`：`airport` (string), `year` (int64), `arrivals` (int64), `late` (int64), `rate` (double)
- `G04.csv`：`month` (string), `arrivals` (int64), `late` (int64), `year` (int64), `month_no` (int64), `rate` (double)
- `G05.csv`：`dow` (int64), `records` (int64), `arrivals` (int64), `late` (int64), `minutes` (double), `cancelled` (int64), `rate` (double), `reference_half_width` (double)
- `G06.csv`：`month` (string), `airport_id` (int64), `arrivals` (int64), `late` (int64), `departures` (int64), `departure_late` (int64), `arrival_pct` (double), `departure_pct` (double)
- `G07.csv`：`flights` (int64), `origin` (string), `destination` (string), `late` (int64), `minutes` (double), `o_lon` (double), `o_lat` (double), `d_lon` (double), `d_lat` (double), `minutes_per_record` (double)
- `G08.csv`：`band` (string), `flights` (int64), `late` (int64), `positive_delay_minutes` (double), `share` (double)
- `G09.csv`：`cause` (string), `minutes` (double), `observed` (int64), `late_arrivals` (int64), `mean_reported` (double)
- `G10.csv`：`reason` (string), `flights` (int64), `label` (string), `share` (double)
- `G11.csv`：`month` (string), `airport` (string), `operations` (double), `system_impact_delays` (double), `departure_system_impact` (double), `occurred_at_delays` (double), `weather_system_impact` (double), `volume_system_impact` (double), `equipment_system_impact` (double), `runway_system_impact` (double), `other_system_impact` (double), `mean_system_impact_minutes` (double), `total_system_impact_minutes` (double), `airport_id` (int64), `departures` (int64), `departure_late` (int64), `departure_late_minutes` (double), `bts_departure_late_rate` (double), `opsnet_occurrence_per_1000_operations` (double), `system_impact_minutes_per_1000_operations` (double), `month_dt` (date32[day])
- `G12.csv`：`month` (string), `common_pairs` (int64), `t100_only_pairs` (int64), `reporting_only_pairs` (int64), `bts_common` (double), `t100_common` (double), `bts_all` (int64), `t100_all` (double), `absolute_departure_difference` (double), `correlation` (double), `difference` (double)
- `G13.csv`：`month` (string), `url` (string), `sha256` (string), `bytes` (int64), `common_keys` (int64), `one_to_one` (int64), `one_to_many` (int64), `duplicate_reporting_keys` (int64), `marketing_only` (int64), `reporting_only` (int64), `reporting_rows` (int64), `marketing_rows` (int64), `status` (string), `one_to_one_report_share` (double)
- `G14.csv`：`domain` (string), `band` (string), `edges` (int64), `weeks` (int64), `same_delta_pp` (double), `other_delta_pp` (double), `excess_pp` (double), `ci_pp` (string)
- `G15.csv`：`month` (string), `budget_per_100` (int64), `strategy` (string), `efficiency` (double), `eligible` (int64), `inserted` (int64), `proxy` (double), `proxy_per_100` (double)
- `G16.csv`：`month` (string), `cap_pct` (int64), `strategy` (string), `eligible` (int64), `capacity_blocks` (int64), `requested` (int64), `inserted` (int64), `proxy` (double), `efficiency` (double), `max_unit_blocks` (int64), `per_100` (double)
- `N01.csv`：`year` (int64), `mon` (int64), `records` (int64)
- `N02.csv`：`year` (int64), `tail_missing` (double), `bad_dep_clock` (double), `missing_ids` (int64), `arrival_missing` (double), `status_conflict` (double), `bad_status` (int64), `wrong_month` (int64), `dual_observed` (double)
- `N03.csv`：`step` (string), `records` (int64)
- `N04.csv`：`product` (string), `month` (date32[day]), `status` (string), `archive_path` (string)
- `N05.csv`：`month` (string), `records` (int64), `arrivals` (int64), `late15` (int64)
- `N06.csv`：`month` (string), `Delay missing` (double), `Cancelled` (double), `Diverted` (double), `Invalid / conflicting` (double)
- `N07.csv`：`year` (int64), `20-59` (double), `60-119` (double)
- `N08.csv`：`month` (string), `arrivals` (int64), `late15` (int64), `rate` (double), `z` (double)
- `N09.csv`：`month` (string), `arr15_pct` (double)
- `N10.csv`：`month` (string), `arr15_pct` (double)
- `N11.csv`：`month` (string), `arr15` (double), `rolling_mean` (double), `rolling_sd` (double)
- `N12.csv`：`month` (string), `deviation` (double), `cusum` (double)
- `N13.csv`：`year` (int64), `change_pp` (double), `level` (double)
- `N14.csv`：`year` (int64), `arrival_minutes` (int64), `arrivals` (int64)
- `N15.csv`：`year` (int64), `arrival_minutes` (int64), `arrivals` (int64)
- `N16.csv`：`year` (int64), `p50` (int64), `p75` (int64), `p90` (int64), `p95` (int64), `p99` (int64)
- `N17.csv`：`year` (int64), `threshold` (int64), `mean_excess` (double)
- `N18.csv`：`airport` (string), `records` (int64), `arrivals` (int64), `arr15_pct` (double), `late_minutes` (int64), `minutes_per_report` (double), `canc_pct` (double)
- `N19.csv`：`airport` (string), `arrivals` (int64), `arr15_pct` (double), `canc_pct` (double), `late_minutes` (int64)
- `N20.csv`：`degree` (int64), `ccdf_pct` (double)
- `N21.csv`：`iata` (string), `betweenness` (double), `pagerank` (double), `arr15_pct` (double), `records` (int64)
- `N22.csv`：`origin_code` (string), `ORD` (int64), `DEN` (int64), `DFW` (int64), `ATL` (int64), `PHX` (int64), `CLT` (int64), `LAX` (int64), `LAS` (int64), `SEA` (int64), `MCO` (int64)
- `N23.csv`：`iata` (string), `x` (double), `y` (double), `community` (int64), `pagerank` (double)
- `N24.csv`：`index` (string), `Gradient` (double), `Historical min` (double), `Ridge` (double)
- `N25.csv`：`domain` (string), `rule` (string), `ap` (double), `roc_auc` (double), `brier` (double), `n` (int64), `positives` (int64)
- `N26.csv`：`strategy` (string), `budget_per_100` (int64), `proxy_per_100` (double)
- `N27.csv`：`label` (string), `effect` (double), `min` (double), `max` (double), `months` (int64)
- `N28.csv`：`strategy` (string), `budget_per_100` (int64), `inserted_per_100` (double), `proxy_per_100` (double)
- `N29.csv`：`budget_per_100` (int64), `efficiency` (double), `risk_regret` (int64)
- `N30.csv`：`month` (string), `cap_pct` (int64), `spent_pct` (int64), `capacity_blocks` (int64), `requested` (int64)
- `N31.csv`：`airport_name` (string), `passengers_2024` (int64), `passengers_2025` (int64)
- `N32.csv`：`airport_name` (string), `passengers_2025` (int64), `movements_2025` (int64), `cargo_tonnes_2025` (double)
- `U01.csv`：`product` (string), `year` (int64), `months` (int64)
- `U02.csv`：`product` (string), `month` (string), `status` (string), `url` (string), `archive_path` (string), `source_sha256` (string), `declared_zip_bytes` (int64), `csv_bytes` (int64), `observed_zip_bytes` (int64), `parquet_bytes` (int64), `parquet_rows` (int64), `row_groups` (int64), `candidate_urls` (int64), `year` (int64), `calendar_month` (int64), `archive_mib` (double)
- `U03.csv`：`month` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (int64), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64), `wrong_month` (int64), `bad_status` (int64), `status_conflict` (int64), `arrival_missing` (int64), `tail_missing` (int64), `bad_dep_clock` (int64), `missing_ids` (int64), `early` (int64), `exactly_on_time` (int64), `minor_delay` (int64), `dual_observed` (int64), `recovered` (int64), `worsened` (int64), `originally_late` (int64), `signed_average_min` (double), `date` (date32[day]), `arr15_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `cancel_pct` (double), `recovery_pct` (double), `tail_missing_pct` (double), `p50` (double), `p90` (double), `p95` (double), `p99` (double), `per_record_min` (double), `p99_minus_p50` (double)
- `U04.csv`：`month` (string), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `late_minutes` (int64), `cancellations` (int64), `diversions` (int64), `dep_observed` (int64), `dep_late15` (int64), `wrong_month` (int64), `bad_status` (int64), `status_conflict` (int64), `arrival_missing` (int64), `tail_missing` (int64), `bad_dep_clock` (int64), `missing_ids` (int64), `early` (int64), `exactly_on_time` (int64), `minor_delay` (int64), `dual_observed` (int64), `recovered` (int64), `worsened` (int64), `originally_late` (int64), `signed_average_min` (double), `date` (date32[day]), `arr15_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `cancel_pct` (double), `recovery_pct` (double), `tail_missing_pct` (double), `p50` (double), `p90` (double), `p95` (double), `p99` (double), `per_record_min` (double), `p99_minus_p50` (double)
- `U05.csv`：`state` (string), `records` (int64)
- `U06.csv`：`month` (string), `edges` (int64), `paired` (int64), `short_edges` (int64)
- `U07.csv`：`date` (date32[day]), `n` (int64), `observed` (double), `trend` (double), `seasonal` (double), `residual` (double)
- `U08.csv`：`weekday` (int64), `hour` (int64), `arrivals` (int64), `late15` (int64), `pct` (double)
- `U09.csv`：`event` (string), `offset` (int64), `years` (int64), `arrivals` (int64), `effect_pp` (double), `lo` (double), `hi` (double), `p` (double), `draws` (int64), `p_holm` (double), `name` (string)
- `U10.csv`：`airport_id` (int64), `airport` (string), `weeks` (int64), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `cancellations` (int64), `late_minutes` (int64), `arr15_pct` (double), `canc_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `minutes_per_report` (double), `risk_shrunk_pct` (double), `diff_pp` (double), `lo` (double), `hi` (double), `p` (double), `draws` (int64), `p_bh` (double), `p_by` (double)
- `U11.csv`：`airport_id` (int64), `airport` (string), `weeks` (int64), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `cancellations` (int64), `late_minutes` (int64), `arr15_pct` (double), `canc_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `minutes_per_report` (double), `risk_shrunk_pct` (double), `diff_pp` (double), `lo` (double), `hi` (double), `p` (double), `draws` (int64), `p_bh` (double), `p_by` (double), `lon` (double), `lat` (double), `size` (double)
- `U12.csv`：`airport_id` (int64), `airport` (string), `weeks` (int64), `records` (int64), `arrivals` (int64), `late15` (int64), `late60` (int64), `late180` (int64), `cancellations` (int64), `late_minutes` (int64), `arr15_pct` (double), `canc_pct` (double), `arr60_pct` (double), `arr180_pct` (double), `minutes_per_report` (double), `risk_shrunk_pct` (double), `diff_pp` (double), `lo` (double), `hi` (double), `p` (double), `draws` (int64), `p_bh` (double), `p_by` (double), `airport_fraction` (double), `minute_fraction` (double)
- `U13.csv`：`year` (int64), `arrival_minutes` (int64), `arrivals` (int64), `prob` (double)
- `U14.csv`：`year` (int64), `nodes` (int64), `edges` (int64), `records` (int64), `observed_records` (int64), `density` (double), `reciprocity` (double), `largest_component` (int64), `route_volume_hhi` (double), `route_delay_gini` (double)
- `U15.csv`：`design` (string), `stratum` (string), `contrast` (string), `edges` (int64), `weeks` (int64), `effect_pp` (double), `lo` (double), `hi` (double), `draws` (int64), `name` (string)
- `U16.csv`：`iata` (string), `weather_band` (string), `edges` (int64), `paired` (int64), `pct` (double)
- `U17.csv`：`domain` (string), `fraction` (double), `rule` (string), `months` (int64), `delta_pp` (double), `lo_pp` (double), `hi_pp` (double), `win_months` (int64), `label` (string)
- `U18.csv`：`fraction` (double), `rule` (string), `coverage` (double), `months` (int64)
- `U19.csv`：`budget` (int64), `efficiency` (double), `contrast` (string), `months` (int64), `effect` (double), `lo` (double), `hi` (double), `negative_months` (int64), `min` (double), `max` (double), `label` (string)
- `U20.csv`：`strategy` (string), `budget_per_100` (int64), `eligible` (int64), `inserted` (int64), `proxy` (double), `in_per_100` (double), `proxy_per_eligible_100` (double)
- `U21.csv`：`airport_name` (string), `passenger_rank` (int64), `source_sheet_row` (int64), `passengers_2025` (int64), `passengers_2024_as_reported` (int64), `cargo_tonnes_2025` (double), `movements_2025` (int64), `airport_code` (string)
- `U22.csv`：`carrier` (int64), `code` (string), `arrivals` (int64), `full_arrivals` (int64), `airport_months` (int64), `time_months` (int64), `observed_full_pct` (double), `observed_common_pct` (double), `standardized_pct` (double), `diff_pp` (double), `lo` (double), `hi` (double), `draws` (int64)
- `U23.csv`：`month` (string), `cap_pct` (int64), `efficiency` (double), `strategy` (string), `eligible` (int64), `capacity_blocks` (int64), `requested` (int64), `inserted` (int64), `proxy` (double), `max_unit_blocks` (int64), `spent_pct` (int64), `proxy_per_100` (double), `capacity_per_request` (double)
- `U24.csv`：`domain` (string), `rule` (string), `precision` (double), `recall` (double), `probability_threshold` (double), `panel` (string), `bin` (int64), `n_bin` (int64), `mean_score` (double), `observed_rate` (double), `threshold_minutes` (double), `n_all` (int64), `positives` (int64), `prevalence` (double), `ap` (double), `roc_auc` (double), `brier` (double)

## 其他数据目录

- `data/manifest/`：来源产品、获取状态、时间范围、文件清单与版本摘要。具体版本键及字段请直接检查对应 JSON。
- `data/research/audit/`：来源对账、数据质量、血缘、统计设计、版本与验收材料；JSON 保留列表和嵌套对象，CSV/XLSX 是可筛选的审计表。
- `data/snapshot/`：冻结研究和场景的快照，未压缩文件是构建入口，`.gz` 文件是经摘要核对的紧凑副本。
- `data/raw/`、`data/warehouse/`：本地原始来源档案及逐行分区数据。部分流程依赖这些输入；它们不随 Pages 发布，也不得作为无关垃圾清理。

## 读取示例

```python
import pandas as pd
import pyarrow.parquet as pq

monthly = pq.read_table("data/research/tables/monthly-audit.parquet").to_pandas()
figure = pd.read_csv("data/figure-data/F01.csv", encoding="utf-8-sig")
```

从头复算的输入获取范围、散列验证和发布边界见 [`docs/reproduce.md`](reproduce.md)。不得仅凭文件修改时间推断快照日期或版本。
