"""Index NOAA event starts near the established 12-airport panel; join monthly certified turn edges."""

import hashlib
import json
import re

import airportsdata
import duckdb
import numpy as np
import pandas as pd
import requests

from acquire import ROOT, write_json
from analyze import OUT
from full_figures import turn_edge_files

DIRECTORY = 'https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/'
EVENTS = {'Thunderstorm Wind','Hail','Tornado','Lightning','Flash Flood','Heavy Rain','Winter Storm','Heavy Snow','Ice Storm','High Wind'}
COLUMNS = ['EVENT_ID','EVENT_TYPE','BEGIN_DATE_TIME','CZ_TIMEZONE','BEGIN_LAT','BEGIN_LON']


def main():
    research=json.loads((OUT/'research.json').read_text(encoding='utf-8'))
    turns=json.loads((OUT/'turns.json').read_text(encoding='utf-8'))
    opsnet=json.loads((OUT/'opsnet.json').read_text(encoding='utf-8'))
    assert research['snapshot']==turns['snapshot']==opsnet['snapshot']
    airports=airportsdata.load('IATA')
    selected=sorted({r['airport'] for r in opsnet['panel']})
    out=ROOT/'data/raw/storm-events';out.mkdir(parents=True,exist_ok=True)
    index=requests.get(DIRECTORY,timeout=45);index.raise_for_status()
    manifests, nearby = [], []
    for year in (2024,2025):
        names=re.findall(rf'StormEvents_details-ftp_v1\.0_d{year}_c\d{{8}}\.csv\.gz',index.text)
        name=max(names); url=DIRECTORY+name; file=out/name
        if not file.exists():
            raw=requests.get(url,timeout=90);raw.raise_for_status()
            tmp=file.with_suffix('.tmp');tmp.write_bytes(raw.content);tmp.replace(file)
        df=pd.read_csv(file,usecols=COLUMNS,encoding='latin1')
        if df.EVENT_ID.duplicated().any(): raise ValueError(f'Unexpected duplicate event ID in {name}')
        eligible=df[df.EVENT_TYPE.isin(EVENTS)].copy()
        dt=pd.to_datetime(eligible.BEGIN_DATE_TIME,format='%d-%b-%y %H:%M:%S',errors='coerce')
        offsets=pd.to_numeric(eligible.CZ_TIMEZONE.str.extract(r'^[A-Z]+(-\d+)$')[0])
        eligible['utc']=dt-pd.to_timedelta(offsets,unit='h')
        valid=eligible.dropna(subset=['utc','BEGIN_LAT','BEGIN_LON'])
        valid=valid[valid.BEGIN_LAT.between(10,70)&valid.BEGIN_LON.between(-180,-60)]
        for code in selected:
            station=airports[code];lat=float(station['lat']);lon=float(station['lon'])
            a=np.sin(np.radians(valid.BEGIN_LAT-lat)/2)**2+np.cos(np.radians(lat))*np.cos(np.radians(valid.BEGIN_LAT))*np.sin(np.radians(valid.BEGIN_LON-lon)/2)**2
            dist=12742*np.arcsin(np.sqrt(a.clip(0,1)))
            s=valid.loc[dist<=50,['EVENT_ID','EVENT_TYPE','BEGIN_LAT','BEGIN_LON','utc']].copy()
            s['airport']=code;s['km']=dist[s.index];s['airport_lat']=lat;s['airport_lon']=lon
            nearby.append(s)
        manifests.append({'year':year,'url':url,'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'bytes':file.stat().st_size,
                          'rows':len(df),'event_types_selected':len(eligible),'valid_location_time':len(valid)})
        print(year,len(df),len(valid),flush=True)
    events=pd.concat(nearby,ignore_index=True).rename(columns={'EVENT_ID':'event_id','EVENT_TYPE':'event_type','BEGIN_LAT':'lat','BEGIN_LON':'lon'})
    events['hour']=events.utc.dt.floor('h')
    if events.empty:raise ValueError('No events near panel airports')
    files=[str(p) for p in turn_edge_files() if '2024-' in p.name or '2025-' in p.name]
    if len(files)!=24:raise ValueError('Incomplete 24-month support')
    with duckdb.connect() as conn:
        conn.register('events',events)
        d=conn.execute('''with h as (
            select iata, date_trunc('hour',scheduled_utc) as ts,count(*) n,
                   count(*) filter(where dep_delay>=15) late
            from read_parquet($files) where iata in(select distinct airport from events) group by all
        ), windows as (
            select distinct airport,hour,k, hour+k*interval 1 hour as ts from events cross join range(-6,13) r(k)
        ), pairs as (
            select w.*,a.n event_n,a.late event_late,b.n control_n,b.late control_late
            from windows w join h a on a.iata=w.airport and a.ts=w.ts
                           join h b on b.iata=w.airport and b.ts=w.ts-interval 7 day
            where not exists (select 1 from windows e where e.airport=w.airport and e.ts=b.ts)
        ) select k, count(*) as paired_hours, sum(event_n) event_n,sum(event_late) event_late,
                 sum(control_n) control_n,sum(control_late) control_late from pairs group by k order by k''',{'files':files}).fetchdf()
    for key in ('event_n','event_late','control_n','control_late'):
        d[key]=d[key].astype('int64')
    out_rows=events.drop(columns='hour').assign(utc=events.utc.dt.strftime('%Y-%m-%dT%H:%M:%SZ')).to_dict('records')
    write_json(ROOT/'data/manifest/storm-events.json',{'listing':DIRECTORY,'sources':manifests,'airports':selected})
    write_json(OUT/'storm-events.json',{'snapshot':research['snapshot'],'events':out_rows,'alignment':d.to_dict('records'),
        'contract':'Selected NOAA weather categories, starting coordinates within 50 km, 2024–2025. Airport × event-start hour deduplicated. Baseline seven days earlier UTC, excludes overlap with another indexed window. Selected turn edges only; comparisons are descriptive and event windows may overlap.'})
    print(f'{len(out_rows):,} airport-event pairs, {events.event_id.nunique():,} events, {len(d)} aligned offsets')


if __name__=='__main__':
    main()
