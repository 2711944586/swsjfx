"""Build analysis assets and expose a BTS fact view with stable source-row identity."""

import csv
import json
from collections import Counter

import duckdb
from pyarrow.parquet import ParquetFile

from .common import AUDIT, DATA, OUTPUT, ROOT, SNAPSHOT, TABLES, WAREHOUSE, dump, fingerprint, load, relative
from .scan import COUNTS, FLIGHTS, inventory, write_table

FACT_SQL = """
CREATE OR REPLACE TEMP VIEW reporting_fact AS
SELECT regexp_extract(filename, '([0-9]{4}-[0-9]{2})[.]parquet$', 1)||':'||file_row_number AS flight_id,
       FlightDate AS flight_date, strftime(FlightDate,'%Y-%m') AS flight_month,
       OriginAirportID AS origin_airport_id, DestAirportID AS destination_airport_id,
       Origin AS origin_iata, Dest AS destination_iata, DOT_ID_Reporting_Airline AS reporting_carrier_id,
       Reporting_Airline AS reporting_carrier, Flight_Number_Reporting_Airline AS flight_number,
       NULL::VARCHAR AS aircraft_type, NULLIF(trim(Tail_Number),'') AS tail_number,
       CRSDepTime AS scheduled_departure_local_hhmm, CRSArrTime AS scheduled_arrival_local_hhmm,
       DepTime AS actual_departure_local_hhmm, ArrTime AS actual_arrival_local_hhmm,
       DepDelay AS departure_delay_minutes, ArrDelay AS arrival_delay_minutes,
       Cancelled AS cancelled_code, Diverted AS diverted_code, CancellationCode AS cancellation_reason,
       LateAircraftDelay, CarrierDelay, WeatherDelay, NASDelay, SecurityDelay,
       CRSElapsedTime, ActualElapsedTime, Distance,
       CASE WHEN Cancelled IS NULL OR Diverted IS NULL OR Cancelled NOT IN (0,1) OR Diverted NOT IN (0,1) THEN 'invalid_status'
            WHEN Cancelled=1 AND Diverted=1 THEN 'status_conflict'
            WHEN Cancelled=1 THEN 'cancelled' WHEN Diverted=1 THEN 'diverted'
            WHEN coalesce(isfinite(ArrDelay),false) THEN 'valid_normal_arrival' ELSE 'arrival_delay_missing' END AS quality_status,
       'BTS reporting carrier' AS source, regexp_extract(filename, '[^/\\\\]+$') AS source_partition,
       file_row_number AS source_row_number
FROM __INPUT__
"""


def open_fact(conn, files):
    # DuckDB's relation alias avoids interpolating filesystem paths into DDL.
    conn.read_parquet(files, filename=True, file_row_number=True).create_view('reporting_parquet_input')
    conn.execute(FACT_SQL.replace('__INPUT__', 'reporting_parquet_input'))


def turns_files():
    frozen = load(SNAPSHOT / 'turns.json')
    audit = {r['month']: r for r in load(AUDIT/'acquisition-inventory.json') if r['product']=='reporting'}
    paths = []
    for r in frozen['coverage']:
        month = r['month']
        files = sorted((WAREHOUSE/'turns').glob(f"{month}-{audit[month]['source_sha256'][:12]}-*.parquet"))
        if len(files) != 1 or ParquetFile(files[0]).metadata.num_rows != r['edges']:
            raise ValueError(f'Turn cache cannot be linked uniquely to the frozen inputs: {month}')
        paths.append(str(files[0]))
    return paths


def inventories():
    """Record every local data file without making new copies of inputs."""
    files = []
    for path in sorted(p for p in DATA.rglob('*') if p.is_file()):
        count = fields = None
        if path.suffix.lower() == '.parquet':
            pq = ParquetFile(path)
            count, fields = pq.metadata.num_rows, pq.schema_arrow.names
        files.append({'path': relative(path), 'bytes': path.stat().st_size, 'rows': count, 'fields': fields})
    dump(AUDIT/'asset-map.json', files)
    return files


def dictionaries():
    assets = []
    for path in sorted(TABLES.glob('*.parquet')):
        file = ParquetFile(path)
        assets.append({'file': relative(path), 'rows': file.metadata.num_rows,
                       'bytes': path.stat().st_size, 'sha256': fingerprint(path),
                       'fields': {f.name: str(f.type) for f in file.schema_arrow}})
    dump(AUDIT/'dataset-versions.json', assets)


def main():
    for path in (AUDIT, TABLES, OUTPUT/'spill'):
        path.mkdir(parents=True, exist_ok=True)
    assets = inventories()
    _, audit, _ = inventory()
    files = [str(ROOT/audit[m]['path']) for m in sorted(audit)]
    turns = turns_files()
    with duckdb.connect(config={'threads': 4, 'memory_limit': '3GB', 'temp_directory': str(OUTPUT/'spill')}) as conn:
        open_fact(conn, files)
        schema = conn.sql('DESCRIBE reporting_fact').fetchall()
        fact_n = conn.sql('SELECT count(*) FROM reporting_fact').fetchone()[0]
        if fact_n != sum(r['records'] for r in audit.values()):
            raise ValueError('Fact view population differs from frozen audit')
        dump(AUDIT/'fact-schema.json', {'rows': fact_n, 'fields': {r[0]:r[1] for r in schema},
              'identity': 'source month and zero-based Parquet physical row; not a natural flight key',
              'aircraft_type': 'Not present in the existing projection; NULL is not an aircraft type.',
              'clocks': 'Local HHMM, not UTC timestamps; use src/turns.py for audited operating-time conversions.'})
        queries = {
           'airport-month': f"""SELECT strftime(day,'%Y-%m') AS month, dest AS airport_id, min(dest_iata) AS airport,
               {COUNTS}, count(*) FILTER(WHERE nullif(trim(Tail_Number),'') IS NULL) AS tail_missing,
               count(*) FILTER(WHERE normal AND NOT coalesce(valid,false)) AS arrival_missing
               FROM f WHERE day IS NOT NULL AND dest IS NOT NULL GROUP BY month,dest ORDER BY month,dest""",
           'route-month': f"""SELECT strftime(day,'%Y-%m') AS month, origin, dest, min(origin_iata) AS origin_code,
               min(dest_iata) AS dest_code, {COUNTS}
               FROM f WHERE day IS NOT NULL AND origin IS NOT NULL AND dest IS NOT NULL
               GROUP BY month,origin,dest ORDER BY month,origin,dest""",
           'airport-carrier-month': f"""SELECT strftime(day,'%Y-%m') AS month, dest AS airport_id, carrier,
               min(dest_iata) AS airport, min(carrier_code) AS code, {COUNTS},
               count(*) FILTER(WHERE nullif(trim(Tail_Number),'') IS NULL) AS tail_missing
               FROM f WHERE day IS NOT NULL AND dest IS NOT NULL AND carrier IS NOT NULL
               GROUP BY month,dest,carrier ORDER BY month,dest,carrier""",
           'delay-frequency': """SELECT year(day) AS year, CAST(arr AS DOUBLE) AS arrival_minutes, count(*) AS arrivals
               FROM f WHERE day IS NOT NULL AND valid GROUP BY year,arr ORDER BY year,arr""",
        }
        for name, query in queries.items():
            write_table(conn, name, f'WITH f AS ({FLIGHTS}) {query}', files=files)
        write_table(conn, 'turn-airport-month', """SELECT strftime(operating_day,'%Y-%m') AS month, airport,
                min(iata) AS iata, count(*) AS edges, count(placebo) AS paired, avg(gap) AS mean_gap_min,
                count(*) FILTER(WHERE gap<60) AS short_edges, count(*) FILTER(WHERE prior_delay>=15) AS prior_late,
                count(*) FILTER(WHERE dep_delay>=15) AS subsequent_late
                FROM read_parquet($files) GROUP BY month,airport ORDER BY month,airport""", files=turns)
        if conn.execute('select count(*) from read_parquet(?) where gap not between 20 and 240 or gap is null', [turns]).fetchone()[0]:
            raise ValueError('Out-of-window turn in existing cache')
        write_table(conn, 'turn-week-strata', """
            WITH edges AS (SELECT * FROM read_parquet($files)),
              weather AS (SELECT * FROM read_parquet($weather)), joined AS (
                SELECT e.*, w.obs_utc, w.wind_ms, w.visibility_m, w.quality_tier
                FROM edges e ASOF LEFT JOIN weather w ON e.iata=w.iata AND e.scheduled_utc>=w.obs_utc
              )
            SELECT date_trunc('week', operating_day)::DATE AS operating_week, iata, daypart,
                   (CASE WHEN gap<60 THEN '20-59' WHEN gap<120 THEN '60-119' ELSE '120-240' END) AS gap_band,
                   CASE WHEN obs_utc IS NULL OR scheduled_utc-obs_utc>INTERVAL '90 minutes' THEN 'unmatched'
                        WHEN wind_ms>=10 OR visibility_m<=3000 THEN 'adverse' ELSE 'other-observed' END AS weather_band,
                   CASE WHEN weather_band='unmatched' THEN NULL ELSE quality_tier END AS weather_quality_tier,
                   count(*) AS edges, count(placebo) AS paired,
                   count(*) FILTER(WHERE placebo IS NOT NULL AND prior_delay<15) AS prior_ok,
                   count(*) FILTER(WHERE placebo IS NOT NULL AND prior_delay>=15) AS prior_late,
                   count(*) FILTER(WHERE placebo IS NOT NULL AND prior_delay<15 AND dep_delay>=15) AS same_ok,
                   count(*) FILTER(WHERE placebo IS NOT NULL AND prior_delay>=15 AND dep_delay>=15) AS same_late,
                   count(*) FILTER(WHERE placebo IS NOT NULL AND prior_delay<15 AND placebo>=15) AS other_ok,
                   count(*) FILTER(WHERE placebo IS NOT NULL AND prior_delay>=15 AND placebo>=15) AS other_late
            FROM joined GROUP BY ALL ORDER BY operating_week,iata,daypart,gap_band,weather_band,weather_quality_tier
        """, files=turns, weather=str(WAREHOUSE/'noaa.parquet'))
        write_table(conn, 'noaa-airport-hour', """
          SELECT iata, date_trunc('hour',obs_utc) AS hour_utc, quality_tier,
                 count(*) AS observations, avg(wind_ms) AS mean_wind_ms,
                 min(visibility_m) AS minimum_visibility_m
          FROM read_parquet($source) GROUP BY ALL ORDER BY iata,hour_utc,quality_tier
        """, source=str(WAREHOUSE/'noaa.parquet'))
        write_table(conn, 'scenario-month', """SELECT * FROM read_csv_auto($source) ORDER BY month,airport_id,carrier,daypart""",
                    source=str(SNAPSHOT/'scenario-monthly.csv'))
        replay = load(SNAPSHOT/'turns.json')['replay']
        out = TABLES/'replay-scenarios.csv'
        rows = [dict(month=r['month'], **scenario) for r in replay for scenario in r['scenarios']]
        with out.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=rows[0].keys()); writer.writeheader(); writer.writerows(rows)
    dictionaries()
    dump(AUDIT/'lineage.json', {
        'reporting_fact': {'script': 'src/research/assets.py', 'inputs': [relative(ROOT/p) for p in files],
                          'stages': ['data/manifest/acquisition.json', 'src/ingest.py', 'data/manifest/audit.json']},
        'turn-week-strata': {'inputs': [*[relative(ROOT/p) for p in turns], 'data/warehouse/noaa.parquet'],
                             'stages': ['src/turns.py', 'src/weather.py', 'src/research/assets.py']},
        'scenario-month': {'inputs': ['data/snapshot/scenario-monthly.csv'], 'stages': ['src/analyze.py']},
        'replay-scenarios': {'inputs': ['data/snapshot/turns.json'], 'stages': ['src/turns.py'],
                             'warning': 'Normalized existing actual-insertion replay; not a new simulated ledger.'},
    })
    print(f'{len(assets):,} local data assets mapped; reporting fact view: {fact_n:,} source rows', flush=True)


if __name__ == '__main__':
    main()
