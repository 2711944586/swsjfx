'''Acquire archived ASA airline data without assigning unsupported stable IDs.'''

import bz2
import hashlib
from concurrent.futures import ThreadPoolExecutor

import duckdb
import pyarrow as pa
from pyarrow import csv

from acquire import ROOT, session, write_json

BASE='https://www.stat.ucdavis.edu/~duncan/Data/rdatasciencecases/Airline'
CACHE=ROOT/'data/raw/asa'
OUT=ROOT/'data/manifest/legacy.json'
YEARS=(1989,*range(1990,2001))
FIELDS={**{k:pa.int32() for k in ('Year','Month','Cancelled','Diverted','ArrDelay')}, 'Dest':pa.string()}
SQL='''select Year as year, Month as month, Dest as airport, count(*) as flights,
 count(*) filter (where Cancelled=1) as cancelled,
 count(*) filter (where Diverted=1) as diverted,
 count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay is not null) as arrivals,
 count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15) as late,
 count(*) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=60) as late_60,
 coalesce(sum(ArrDelay) filter (where Cancelled=0 and Diverted=0 and ArrDelay>=15),0) as minutes,
 count(*) filter (where Cancelled not in (0,1) or Diverted not in (0,1) or Cancelled+Diverted>1
 or Cancelled is null or Diverted is null or Dest is null or Year is null or Month is null) as bad
from block group by all'''


def archive(year):
    target=CACHE/f'{year}.csv.bz2'
    url=f'{BASE}/{year}.csv.bz2'
    temp=target.with_suffix('.part')
    if not target.is_file():
        try:
            with session() as conn, conn.get(url,stream=True,timeout=(10,50)) as r:
                r.raise_for_status()
                with temp.open('wb') as stream:
                    for chunk in r.iter_content(1024**2): stream.write(chunk)
                if r.headers.get('Content-Length') and temp.stat().st_size!=int(r.headers['Content-Length']):
                    raise ValueError('incomplete archive')
            with temp.open('rb') as stream:
                if stream.read(3)!=b'BZh': raise ValueError('not bzip2')
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    with target.open('rb') as stream: dig=hashlib.file_digest(stream,'sha256').hexdigest()
    return target, {'year':year,'url':url,'sha256':dig,'bytes':target.stat().st_size}


def prepare(year):
    try:
        path, meta=archive(year)
        result={}
        with bz2.open(path,'rb') as source, duckdb.connect() as conn:
            conn.execute('set threads=2')
            parser=csv.open_csv(source,read_options=csv.ReadOptions(block_size=8*1024**2),
                 convert_options=csv.ConvertOptions(include_columns=list(FIELDS),column_types=FIELDS,strings_can_be_null=True))
            for block in parser:
                conn.register('block',block)
                cursor=conn.execute(SQL)
                names=[c[0] for c in cursor.description][3:-1]
                for y,m,a,*counts,bad in cursor.fetchall():
                    if y!=year or not 1<=m<=12 or bad:
                        raise ValueError('year, month, airport or flight status invalid')
                    key=(m,a)
                    if key not in result: result[key]=[0]*len(counts)
                    for i,value in enumerate(counts): result[key][i]+=value
        if set(m for m,a in result)!=set(range(1,13)):
            raise ValueError('incomplete set of months')
        records=[{'month':f'{year}-{m:02d}','airport':airport,**dict(zip(names,metrics))}
                 for (m,airport),metrics in sorted(result.items())]
        return meta | {'status':'passed','records':sum(r['flights'] for r in records),'airports':records}
    except Exception as err:
        return {'year':year,'url':f'{BASE}/{year}.csv.bz2','status':'failed','error':f'{type(err).__name__}: {err}'}


def main():
    import json
    CACHE.mkdir(parents=True,exist_ok=True)
    prior={r['year']:r for r in json.loads(OUT.read_text(encoding='utf-8'))} if OUT.is_file() else {}
    jobs=[y for y in YEARS if prior.get(y,{}).get('status')!='passed']
    with ThreadPoolExecutor(3) as pool:
        for result in pool.map(prepare,jobs):
            y=result['year'];prior[y]=result
            write_json(OUT,[prior[k] for k in sorted(prior)])
            print(y,result['status'],result.get('records',result.get('error')),flush=True)
    if any(v['status']!='passed' for v in prior.values()): raise SystemExit(1)


if __name__=='__main__':
    main()
