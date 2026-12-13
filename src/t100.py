'''Compare T-100 scheduled passenger segment departures at a common grain.'''

import csv
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

import duckdb
from bs4 import BeautifulSoup

from acquire import ROOT, session, write_json
from analyze import OUT, rows

URL = 'https://www.transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FIM&QO_fu146_anzr='
CACHE = ROOT / 'data/raw/t100'
FIELDS = ['DEPARTURES_PERFORMED','SEATS','PASSENGERS','AIRLINE_ID','ORIGIN_AIRPORT_ID','DEST_AIRPORT_ID','YEAR','MONTH','CLASS']


def get(year, period='All'):
    dest = CACHE / (f'{year}.zip' if period=='All' else f'{year}-{int(period):02d}.zip')
    tmp = dest.with_suffix('.part')
    if not dest.exists():
        try:
            with session() as conn:
                r = conn.get(URL,timeout=(10,30))
                r.raise_for_status()
                form = BeautifulSoup(r.text,'html.parser').find('form',id='form1')
                args = {i['name']:i.get('value','') for i in form.find_all('input',type='hidden') if i.get('name')}
                args.update({k:'on' for k in FIELDS + ['chkDownloadZip']})
                args.update(cboGeography='All',cboYear=str(year),cboPeriod=period,btnDownload='Download')
                with conn.post(URL,data=args,stream=True,timeout=(10,80)) as response:
                    response.raise_for_status()
                    if 'zip' not in response.headers.get('Content-Type',''):
                        raise ValueError(f'T-100 did not return ZIP for {year}')
                    with tmp.open('wb') as stream:
                        for item in response.iter_content(chunk_size=1024**2):
                            stream.write(item)
            with ZipFile(tmp) as z:
                if z.testzip() is not None:
                    raise ValueError(f'T-100 ZIP CRC failed {year}')
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    with dest.open('rb') as binary:
        digest = hashlib.file_digest(binary,'sha256').hexdigest()
    return {'year':year,'period':period,'bytes':dest.stat().st_size,'sha256':digest,'url':URL,'status':'cached'}, dest


def get_year(year):
    try:
        return [get(year)]
    except Exception as error:
        first = [({'year':year,'period':'All','url':URL,'status':'failed','error':str(error)},None)]
    fallback = []
    for period in map(str, range(1,13)):
        try:
            fallback.append(get(year, period))
        except Exception as error:
            fallback.append(({'year':year,'period':period,'url':URL,'status':'failed','error':str(error)},None))
    return first + fallback


def project(path):
    target = ROOT / 'data/warehouse/t100' / f'{path.stem}.csv.gz'
    target.parent.mkdir(parents=True,exist_ok=True)
    tmp = target.with_suffix('.part')
    try:
        with ZipFile(path) as z:
            name, = [m for m in z.namelist() if m.lower().endswith('.csv') and m.lower()!='documentation.csv']
            with z.open(name) as part, gzip.open(tmp,'wb') as stream:
                header = part.readline()
                names = next(csv.reader([header.decode('utf-8-sig').strip()]))
                if any(k not in names for k in FIELDS):
                    raise ValueError(f'T-100 missing required fields: {names}')
                stream.write(header)
                while buf := part.read(1024**2):
                    stream.write(buf)
        tmp.replace(target)
    finally:
        tmp.unlink(missing_ok=True)
    return str(target)


QUERY = '''
with bt as (
  select strftime(FlightDate,'%Y-%m') as month, DOT_ID_Reporting_Airline as carrier,
         OriginAirportID as orig, DestAirportID as dest,
         count(*) filter (where Cancelled=0 and DepDelay is not null) as bts
  from read_parquet($files)
  group by all having bts>0
), seg as (
  select printf('%04d-%02d',"YEAR"::int,"MONTH"::int) as month, airline_id as carrier,
         origin_airport_id as orig, dest_airport_id as dest,
         sum(departures_performed) as t100
  from read_csv_auto($tfiles, union_by_name=true,header=true) where class='F' and seats>0
  group by all having t100>0
), aligned as (
  select coalesce(bt.month,seg.month) as month,bts,t100 from bt full join seg using(month,carrier,orig,dest)
)
select month,
  count(*) filter (where bts is not null and t100 is not null) as common_pairs,
  count(*) filter (where bts is null) as t100_only_pairs,
  count(*) filter (where t100 is null) as reporting_only_pairs,
  sum(bts) filter (where t100 is not null) as bts_common,
  sum(t100) filter (where bts is not null) as t100_common,
  sum(bts) as bts_all, sum(t100) as t100_all,
  sum(abs(t100-bts)) as absolute_departure_difference,
  corr(t100,bts) as correlation
from aligned where month in (select distinct month from bt) group by month order by month
'''


def main():
    CACHE.mkdir(parents=True,exist_ok=True)
    result, paths = [], []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for batch in pool.map(get_year, [2024,2025,2026]):
            for log, path in batch:
                result.append(log)
                print(log,flush=True)
                if path is not None:
                    paths.append(project(path))
    if not paths:
        raise ValueError('No verified T-100 archives')
    audit = json.loads((ROOT / 'data/manifest/audit.json').read_text(encoding='utf-8'))
    research = json.loads((OUT / 'research.json').read_text(encoding='utf-8'))
    frozen = {r['month']:r['sha256'] for r in research['audit'] if r['status']=='passed'}
    files = [str(ROOT / r['path']) for r in audit if r['month']>='2024-01' and r.get('sha256')==frozen.get(r['month'])]
    with duckdb.connect() as conn:
        comparison = rows(conn,QUERY,{'files':files,'tfiles':paths})
    assert all((r['bts_common'] or 0) <= (r['bts_all'] or 0)
               and (r['t100_common'] or 0) <= (r['t100_all'] or 0) for r in comparison)
    write_json(OUT / 't100.json', {'snapshot':research['snapshot'],'sources':result,'comparison':comparison,
                'contract':'BTS non-cancelled departures with DepDelay vs T-100 class F positive-seat performed departures, matched by month, DOT carrier, directed airport IDs.'})


if __name__ == '__main__':
    main()
