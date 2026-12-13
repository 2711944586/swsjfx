'''Stream BTS reporting ZIPs into projected Parquet and audit every month.'''

import argparse
import json
import math
from pathlib import Path
from zipfile import ZipFile

import duckdb
import pyarrow as pa
from pyarrow import csv, parquet

from acquire import ROOT, write_json
from project_paths import manifest_path, stored_path

# Keep signed delays, plans and actuals; zeros and nulls are not interchangeable.
COLS = {
    'FlightDate': pa.date32(), 'DOT_ID_Reporting_Airline': pa.int32(),
    'Reporting_Airline': pa.string(), 'Flight_Number_Reporting_Airline': pa.string(),
    'Tail_Number': pa.string(), 'OriginAirportID': pa.int32(), 'DestAirportID': pa.int32(),
    'Origin': pa.string(), 'Dest': pa.string(), 'CRSDepTime': pa.string(), 'CRSArrTime': pa.string(),
    'DepTime': pa.string(), 'ArrTime': pa.string(), 'CancellationCode': pa.string(), 'DepDelay': pa.float32(),
    'ArrDelay': pa.float32(), 'Cancelled': pa.float32(), 'Diverted': pa.float32(),
    'CRSElapsedTime': pa.float32(), 'ActualElapsedTime': pa.float32(),
    'LateAircraftDelay': pa.float32(), 'CarrierDelay': pa.float32(), 'WeatherDelay': pa.float32(),
    'NASDelay': pa.float32(), 'SecurityDelay': pa.float32(), 'Distance': pa.float32(),
}
REQUIRED = set(COLS) - {'LateAircraftDelay', 'CarrierDelay', 'WeatherDelay', 'NASDelay', 'SecurityDelay'}

AUDIT_SQL = '''
select count(*) records,
       count(*) filter (where FlightDate is null or strftime(FlightDate,'%Y-%m') <> $month) wrong_month,
       count(*) filter (where Cancelled is null or Diverted is null or Cancelled not in (0,1)
                        or Diverted not in (0,1)) bad_status,
       count(*) filter (where Cancelled=1 and Diverted=1) ambiguous_status,
       count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay is not null) arrivals,
       count(*) filter (where Cancelled=1 and Diverted=0) cancellations,
       count(*) filter (where Diverted=1 and Cancelled=0) diversions,
       count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay is null) arrival_missing,
       count(*) filter (where nullif(trim(Tail_Number),'') is null) tail_missing,
       count(*) filter (where OriginAirportID is null or DestAirportID is null
                              or DOT_ID_Reporting_Airline is null) missing_ids,
       count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15) arrivals_late,
       coalesce(sum(ArrDelay) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15),0) late_minutes,
       count(*) filter (where Cancelled=0 and DepDelay is not null) departures_observed,
       count(*) filter (where Cancelled=0 and DepDelay>=15) departures_late
from read_parquet($file)
'''


def project(row, target):
    path = manifest_path(row['path'])
    with ZipFile(path) as archive, archive.open(row['csv_member']) as payload:
        reader = csv.open_csv(payload,
            read_options=csv.ReadOptions(block_size=8 * 1024 * 1024, encoding='latin1'),
            convert_options=csv.ConvertOptions(include_columns=list(COLS),
                include_missing_columns=True, column_types=COLS, strings_can_be_null=True))
        with parquet.ParquetWriter(target, reader.schema, compression='zstd') as writer:
            for batch in reader:
                writer.write_batch(batch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--from-month', default='1987-10')
    parser.add_argument('--to-month', default='2026-09')
    args = parser.parse_args()
    manifest = ROOT / 'data' / 'manifest'
    inventory = json.loads((manifest / 'acquisition.json').read_text(encoding='utf-8'))
    audit = manifest / 'audit.json'
    records = {r['month']: r for r in json.loads(audit.read_text(encoding='utf-8'))} if audit.exists() else {}
    warehouse = ROOT / 'data' / 'warehouse' / 'reporting'
    warehouse.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect()
    failed = False
    for row in inventory:
        month = row['month']
        if (row['source'] != 'reporting' or row['status'] == 'failed' or
                not args.from_month <= month <= args.to_month):
            continue
        target = warehouse / f'{month}.parquet'
        scratch = target.with_suffix('.tmp')
        prev = records.get(month, {})
        if (target.is_file() and prev.get('sha256') == row['sha256'] and prev.get('status') == 'passed'
                and set(COLS).issubset(parquet.read_schema(target).names)):
            continue
        payload = {'month': month, 'sha256': row['sha256'], 'url': row['url'],
                   'zip_bytes': row['bytes'], 'acquisition': row['status']}
        try:
            from csv import reader
            names = next(reader([row['header']]))
            if missing := REQUIRED.difference(names):
                raise ValueError(f'Missing required BTS columns: {sorted(missing)}')
            project(row, scratch)
            cur = conn.execute(AUDIT_SQL, {'file': str(scratch), 'month': month})
            metrics = dict(zip([d[0] for d in cur.description], cur.fetchone()))
            payload.update(metrics)
            assert (metrics['arrivals'] + metrics['arrival_missing'] + metrics['diversions']
                    + metrics['cancellations'] + metrics['ambiguous_status'] == metrics['records'])
            # BTS has a small, explicitly retained overlap flag anomaly in several 2017 months.
            # Exclude those records from outcome denominators and report them; fail above 10 ppm.
            anomaly_rate = metrics['ambiguous_status'] / metrics['records'] if metrics['records'] else 1.0
            if (metrics['wrong_month'] or metrics['bad_status'] or metrics['missing_ids']
                    or metrics['ambiguous_status'] > max(1, math.ceil(metrics['records'] * 1e-5)) or not metrics['records']):
                raise ValueError('Month, status, key or nonempty contract failed')
            scratch.replace(target)
            payload.update(path=stored_path(target), status='passed')
        except Exception as err:
            failed = True
            payload.update(status='failed', error=f'{type(err).__name__}: {err}')
        finally:
            scratch.unlink(missing_ok=True)
        records[month] = payload
        write_json(audit, [records[key] for key in sorted(records)])
        print(month, payload['status'], payload.get('records'), payload.get('error', ''), flush=True)
    if failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
