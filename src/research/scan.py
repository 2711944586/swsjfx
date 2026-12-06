"""Recompute versioned aggregate tables without modifying inputs or importing flight rows into pandas."""

import argparse
import platform
import time

import duckdb
from pyarrow import __version__ as arrow_version
from pyarrow.parquet import ParquetFile

from .common import AUDIT, DATA, MANIFEST, OUTPUT, ROOT, SNAPSHOT, TABLES, WAREHOUSE, dump, fingerprint, load, relative

# Keep the three delay denominators explicit. `normal` is not an alias for `valid`.
FLIGHTS = """
    SELECT FlightDate AS day, OriginAirportID AS origin, DestAirportID AS dest,
           DOT_ID_Reporting_Airline AS carrier, Origin AS origin_iata, Dest AS dest_iata,
           Reporting_Airline AS carrier_code, TRY_CAST(CRSDepTime AS INT) AS hhmm,
           ArrDelay AS arr, DepDelay AS dep, Cancelled, Diverted, Tail_Number,
           (Cancelled=0 AND Diverted=0) AS normal,
           (Cancelled=0 AND Diverted=0 AND isfinite(ArrDelay)) AS valid,
           (Cancelled=0 AND isfinite(DepDelay)) AS dep_valid
    FROM read_parquet($files)
"""
COUNTS = """
    count(*) AS records,
    count(*) FILTER (WHERE valid) AS arrivals,
    count(*) FILTER (WHERE valid AND arr>=15) AS late15,
    count(*) FILTER (WHERE valid AND arr>=60) AS late60,
    count(*) FILTER (WHERE valid AND arr>=180) AS late180,
    sum(CASE WHEN valid AND arr>=15 THEN arr ELSE 0 END) AS late_minutes,
    count(*) FILTER (WHERE Cancelled=1 AND Diverted=0) AS cancellations,
    count(*) FILTER (WHERE Cancelled=0 AND Diverted=1) AS diversions,
    count(*) FILTER (WHERE dep_valid) AS dep_observed,
    count(*) FILTER (WHERE dep_valid AND dep>=15) AS dep_late15
"""


def write_table(conn, name, query, **params):
    path = TABLES / f'{name}.parquet'
    temp = path.with_suffix('.tmp')
    if temp.exists():
        temp.unlink()
    conn.sql(query, params=params).write_parquet(str(temp), compression='zstd')
    temp.replace(path)
    meta = ParquetFile(path).metadata
    print(f'{name}: {meta.num_rows:,} aggregate rows', flush=True)


def inventory():
    audit = {r['month']: r for r in load(MANIFEST / 'audit.json') if r['status'] == 'passed'}
    acquisition = load(MANIFEST / 'acquisition.json')
    catalog = load(MANIFEST / 'catalogue.json')
    catalog_keys = {(r['source'], r['month']): r['options'] for r in catalog['files']}
    rows = []
    for r in acquisition:
        archive = ROOT / r['path'] if 'path' in r else None
        file = WAREHOUSE / r['source'] / f"{r['month']}.parquet"
        valid_file = file.is_file()
        metadata = ParquetFile(file).metadata if valid_file else None
        count = metadata.num_rows if metadata is not None else None
        record = {
            'product': r['source'], 'month': r['month'], 'status': r['status'],
            'url': r.get('url'), 'archive_path': r.get('path'), 'source_sha256': r.get('sha256'),
            'declared_zip_bytes': r.get('bytes'), 'csv_bytes': r.get('csv_bytes'),
            'observed_zip_bytes': archive.stat().st_size if archive and archive.is_file() else None,
            'parquet_bytes': file.stat().st_size if valid_file else None,
            'parquet_rows': count, 'row_groups': metadata.num_row_groups if metadata is not None else None,
            'candidate_urls': len(catalog_keys.get((r['source'], r['month']), [])),
        }
        if r['source'] == 'reporting' and r['month'] in audit:
            prior = audit[r['month']]
            if count != prior['records'] or r['sha256'] != prior['sha256'] or file != ROOT / prior['path']:
                raise ValueError(f"Reporting metadata differs from frozen audit: {r['month']}")
            if record['observed_zip_bytes'] != record['declared_zip_bytes']:
                raise ValueError(f"Reporting ZIP missing or length changed: {r['month']}")
        rows.append(record)
    return rows, audit, catalog


def verify_monthly(conn, audit):
    pairs = {
        'records': 'records', 'arrivals': 'arrivals', 'late15': 'arrivals_late',
        'cancellations': 'cancellations', 'diversions': 'diversions',
        'arrival_missing': 'arrival_missing', 'status_conflict': 'ambiguous_status',
        'bad_status': 'bad_status', 'wrong_month': 'wrong_month',
        'tail_missing': 'tail_missing', 'dep_observed': 'departures_observed',
        'dep_late15': 'departures_late', 'late_minutes': 'late_minutes',
    }
    rows = conn.read_parquet(str(TABLES / 'monthly-audit.parquet'))
    names = rows.columns
    checked = set()
    for raw in rows.fetchall():
        row = dict(zip(names, raw))
        month = row['partition_month']
        original = audit[month]
        if month in checked or row['records'] != sum(row[k] for k in (
            'arrivals', 'cancellations', 'diversions', 'arrival_missing', 'status_conflict', 'bad_status',
        )):
            raise ValueError(f'Partition parity failure: {month}')
        if any(row[left] != original[right] for left, right in pairs.items()):
            raise ValueError((month, {k: (row[k], original[v]) for k, v in pairs.items() if row[k] != original[v]}))
        checked.add(month)
    if checked != audit.keys():
        raise ValueError('Monthly output does not cover the frozen passing partitions.')
    return sorted(checked)


def scans(conn, files, audit):
    write_table(conn, 'monthly-audit', f"""
        WITH b AS ({FLIGHTS.replace('SELECT FlightDate', 'SELECT filename, FlightDate').replace('read_parquet($files)', 'read_parquet($files, filename=true)')}),
        f AS (SELECT *, regexp_extract(filename, '([0-9]{{4}}-[0-9]{{2}})\\.parquet$', 1) AS partition_month FROM b)
        SELECT partition_month, {COUNTS},
               count(*) FILTER (WHERE day IS NULL OR strftime(day, '%Y-%m')<>partition_month) AS wrong_month,
               count(*) FILTER (WHERE Cancelled IS NULL OR Diverted IS NULL
                     OR Cancelled NOT IN (0,1) OR Diverted NOT IN (0,1)) AS bad_status,
               count(*) FILTER (WHERE Cancelled=1 AND Diverted=1) AS status_conflict,
               count(*) FILTER (WHERE normal AND NOT coalesce(valid,false)) AS arrival_missing,
               count(*) FILTER (WHERE nullif(trim(Tail_Number),'') IS NULL) AS tail_missing,
               count(*) FILTER (WHERE hhmm IS NULL OR hhmm NOT BETWEEN 0 AND 2400 OR hhmm%100>=60) AS bad_dep_clock,
               count(*) FILTER (WHERE origin IS NULL OR dest IS NULL OR carrier IS NULL) AS missing_ids,
               count(*) FILTER (WHERE valid AND arr<0) AS early,
               count(*) FILTER (WHERE valid AND arr=0) AS exactly_on_time,
               count(*) FILTER (WHERE valid AND arr BETWEEN 1 AND 14) AS minor_delay,
               count(*) FILTER (WHERE dep_valid AND valid) AS dual_observed,
               count(*) FILTER (WHERE dep_valid AND valid AND dep>=15 AND arr<15) AS recovered,
               count(*) FILTER (WHERE dep_valid AND valid AND dep<15 AND arr>=15) AS worsened,
               count(*) FILTER (WHERE dep_valid AND valid AND dep>=15) AS originally_late,
               avg(arr) FILTER (WHERE valid) AS signed_average_min,
               approx_quantile(arr, [0.5, 0.9, 0.95, 0.99]) FILTER (WHERE valid) AS arrival_quantiles_min
        FROM f GROUP BY partition_month ORDER BY partition_month
    """, files=files)
    checked = verify_monthly(conn, audit)
    print(f'Frozen month counts and minutes: {len(checked)} partitions reconciled', flush=True)
    queries = {
        'airport-day': f"""SELECT day, dest AS airport_id, min(dest_iata) AS airport, {COUNTS}
            FROM f WHERE day IS NOT NULL AND dest IS NOT NULL GROUP BY day,dest ORDER BY day,dest""",
        'carrier-month': f"""SELECT strftime(day,'%Y-%m') AS month, carrier, min(carrier_code) AS code, {COUNTS}
            FROM f WHERE day IS NOT NULL AND carrier IS NOT NULL GROUP BY month,carrier ORDER BY month,carrier""",
        'route-year': f"""SELECT year(day) AS year, origin, dest, min(origin_iata) AS origin_code,
            min(dest_iata) AS dest_code, {COUNTS} FROM f WHERE day IS NOT NULL AND origin IS NOT NULL AND dest IS NOT NULL
            GROUP BY year,origin,dest ORDER BY year,origin,dest""",
        'weekday-hour': f"""SELECT year(day) AS year, month(day) AS month, isodow(day) AS weekday,
            (hhmm % 2400)//100 AS hour, {COUNTS} FROM f WHERE day IS NOT NULL AND hhmm BETWEEN 0 AND 2400 AND hhmm%100<60
            GROUP BY year,month,weekday,hour ORDER BY year,month,weekday,hour""",
    }
    for name, query in queries.items():
        write_table(conn, name, f'WITH f AS ({FLIGHTS}) {query}', files=files)
    return checked


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--threads', type=int, default=4, choices=range(1, 13))
    args = ap.parse_args()
    t0 = time.monotonic()
    for path in (TABLES, AUDIT, OUTPUT / 'spill'):
        path.mkdir(parents=True, exist_ok=True)
    sources = [*sorted(SNAPSHOT.glob('*.*')), *sorted(MANIFEST.glob('*.json'))]
    immutable = {relative(p): fingerprint(p) for p in sources}
    research = load(SNAPSHOT / 'research.json')
    rows, audit, catalog = inventory()
    dump(AUDIT / 'acquisition-inventory.json', rows)
    dump(AUDIT / 'catalogue-calendar.json', [
        {'month': month, 'reporting_audited': month in audit,
         'reported_catalogue_missing': month in catalog['missing_reporting']}
        for month in catalog['target_months']
    ])
    files = [str(ROOT / audit[m]['path']) for m in sorted(audit)]
    with duckdb.connect(config={'threads': args.threads, 'memory_limit': '3GB',
                                'temp_directory': str(OUTPUT / 'spill')}) as conn:
        checked = scans(conn, files, audit)
    if any(fingerprint(ROOT / file) != digest for file, digest in immutable.items()):
        raise ValueError('An audited snapshot or manifest changed during analysis.')
    dump(AUDIT / 'scan.json', {'frozen_snapshot': research['snapshot'], 'input_sha256': immutable,
        'partition_count': len(checked), 'reporting_records': sum(r['records'] for r in audit.values()),
        'python': platform.python_version(), 'duckdb': duckdb.__version__, 'pyarrow': arrow_version,
        'archive_validation': 'manifest SHA-256 linkage and live byte length; archives were not rehashed',
        'elapsed_seconds': round(time.monotonic() - t0, 3)})


if __name__ == '__main__':
    main()
