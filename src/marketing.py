'''Audit marketing-vs-operating metadata without appending duplicate flights.'''

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

import duckdb
from pyarrow import csv, parquet

from acquire import ROOT, acquire, catalogue, write_json
from analyze import OUT, rows


QUERY = '''
with r as (
 select FlightDate::date d, DOT_ID_Reporting_Airline::int c, try_cast(Flight_Number_Reporting_Airline as int) f,
        OriginAirportID::int o, DestAirportID::int t, try_cast(CRSDepTime as int) h, count(*) n
 from read_parquet($r) group by all
), m as (
 select FlightDate::date d, DOT_ID_Operating_Airline::int c, try_cast(Flight_Number_Operating_Airline as int) f,
        OriginAirportID::int o, DestAirportID::int t, try_cast(CRSDepTime as int) h, count(*) n
 from read_parquet($m) group by all
)
select count(*) filter (where r.n is not null and m.n is not null) as common_keys,
       count(*) filter (where r.n=1 and m.n=1) as one_to_one,
       count(*) filter (where r.n=1 and m.n>1) as one_to_many,
       count(*) filter (where r.n>1) as duplicate_reporting_keys,
       count(*) filter (where r.n is null) as marketing_only,
       count(*) filter (where m.n is null) as reporting_only,
       sum(r.n) as reporting_rows,sum(m.n) as marketing_rows
from r full join m using(d,c,f,o,t,h)
'''


def project(path, member, store):
    # Read only anti-duplication keys; cast numerics after supplying cardinality checks.
    fields = ['FlightDate','DOT_ID_Operating_Airline','Flight_Number_Operating_Airline',
              'OriginAirportID','DestAirportID','CRSDepTime']
    with ZipFile(path) as archive, archive.open(member) as payload:
        reader = csv.open_csv(payload,read_options=csv.ReadOptions(block_size=8*1024**2,encoding='latin1'),
                              convert_options=csv.ConvertOptions(include_columns=fields))
        with parquet.ParquetWriter(store,reader.schema,compression='zstd') as writer:
            for batch in reader:
                writer.write_batch(batch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--month',action='append',default=[],help='YYYY-MM; default: every catalogue month with a passed reporting counterpart')
    parser.add_argument('--wait-for-cache',type=int,default=0,help='Wait up to this many seconds per month for a separate download job; do not write into its cache')
    args = parser.parse_args()
    requested = args.month
    inventory = catalogue()
    raw = json.loads((ROOT/'data/manifest/audit.json').read_text(encoding='utf-8'))
    data = json.loads((OUT/'research.json').read_text(encoding='utf-8'))
    frozen = {a['month']:a['sha256'] for a in data['audit'] if a['status']=='passed'}
    months = requested or sorted(month for source,month in inventory if source=='marketing' and month in frozen)
    audited = {a['month']:str(ROOT / a['path']) for a in raw if a['status']=='passed' and a['sha256']==frozen.get(a['month'])}
    cache = ROOT/'data/warehouse/marketing';cache.mkdir(parents=True,exist_ok=True)
    summary = []
    with duckdb.connect() as conn:
        for month in months:
            key = ('marketing',month)
            if month not in audited or key not in inventory:
                summary.append({'month':month,'status':'not_available'});print(summary[-1],flush=True);continue
            if args.wait_for_cache:
                path=ROOT/'data/raw/marketing'/inventory[key][0][0]
                deadline=time.monotonic()+args.wait_for_cache
                while not path.is_file() and time.monotonic()<deadline:
                    time.sleep(2)
                if not path.is_file():
                    summary.append({'month':month,'status':'failed','error':'Download not finalized before the cache deadline'});continue
            datafile = acquire((key,inventory[key]),[])
            if datafile['status']=='failed':
                summary.append(datafile);print(summary[-1],flush=True);continue
            store = cache/f'{month}-{datafile["sha256"][:12]}.parquet'
            try:
                if not store.exists():
                    scratch=store.with_suffix('.tmp')
                    try:
                        project((ROOT / datafile['path']),datafile['csv_member'],scratch)
                        scratch.replace(store)
                    finally:
                        scratch.unlink(missing_ok=True)
                result, = rows(conn,QUERY,{'m':str(store),'r':audited[month]})
                summary.append({k:datafile[k] for k in ('month','url','sha256','bytes')} | result | {'status':'passed'})
            except Exception as err:
                summary.append({'month':month,'url':datafile['url'],'status':'failed','error':str(err)})
            print(summary[-1],flush=True)
    passed=sum(r['status']=='passed' for r in summary)
    write_json(OUT/'marketing.json',{'snapshot':data['snapshot'],
        'calculated_at_utc':datetime.now(timezone.utc).isoformat(),
        'status':'complete' if len(months)>=100 and passed==len(months) else 'partial',
        'months':summary,
        'contract':'Reporting and marketing product aligned on local flight date, operating carrier and flight number, origin/dest airport IDs and scheduled departure HHMM.'})
    if not requested and (len(months) < 100 or passed != len(months)):
        raise SystemExit(f'Full marketing counterpart panel failed: {passed}/{len(months)}')


if __name__ == '__main__':
    main()
