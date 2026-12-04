'''Cache NOAA Global Hourly and extract audited airport-hour observations.'''

import csv
import hashlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pandas as pd

from acquire import ROOT, session, write_json

HISTORY = 'https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv'
BASE = 'https://noaa-global-hourly-pds.s3.amazonaws.com'
ICAO = {'KATL','KDFW','KORD','KDEN','KCLT','KLAX','KJFK','KEWR','KSFO','KMIA','KSEA','KLGA'}
CACHE = ROOT / 'data/raw/noaa'
GHCN = 'https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly'


def get(url, path):
    if path.exists():
        return
    temp = path.with_suffix('.part')
    try:
        with session() as conn, conn.get(url, stream=True, timeout=(10, 30)) as response:
            response.raise_for_status()
            with temp.open('wb') as stream:
                for data in response.iter_content(chunk_size=512 * 1024):
                    stream.write(data)
            length = response.headers.get('Content-Length')
            if length and int(length) != temp.stat().st_size:
                raise ValueError('Truncated NOAA response')
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def measure(encoded, number, quality, missing, scale):
    parts = encoded.split(',')
    if len(parts) <= quality or parts[quality] not in {'0', '1', '4', '5'}:
        return None
    raw = parts[number]
    if not raw.isdigit() or int(raw) == missing:
        return None
    return int(raw) / scale


def load_weather(job):
    airport, station, year = job
    path = CACHE / f'{station}-{year}.csv'
    url = f'{BASE}/{year}/{station}.csv'
    record = {'airport': airport, 'station': station, 'year': year, 'url': url, 'product': 'ISD'}
    try:
        get(url, path)
        combined = []
        with path.open(encoding='utf-8-sig', newline='') as stream:
            for row in csv.DictReader(stream):
                if row['STATION'] != station or not row['DATE'].startswith(str(year)):
                    raise ValueError('Station or year mismatch')
                wind = measure(row['WND'], 3, 4, 9999, 10)
                vis = measure(row['VIS'], 0, 1, 999999, 1)
                if wind is not None and vis is not None:
                    combined.append((airport, pd.Timestamp(row['DATE']), wind, vis))
        data = pd.DataFrame(combined, columns=['iata', 'obs_utc', 'wind_ms', 'visibility_m'])
        if data.empty:
            raise ValueError('No quality-screened observations')
        data['quality_tier'] = 'isd_flagged'
        with path.open('rb') as binary:
            record.update(sha256=hashlib.file_digest(binary, 'sha256').hexdigest(), bytes=path.stat().st_size,
                count=len(data), first=data.obs_utc.min().isoformat(), last=data.obs_utc.max().isoformat(), status='passed')
        return record, data
    except Exception as err:
        return record | {'status': 'unavailable','error': str(err)}, None


def load_ghcn(job):
    airport, station, year = job
    name = f'GHCNh_{station}_{year}.parquet'
    path = CACHE / name
    url = f'{GHCN}/access/by-year/{year}/parquet/{name}'
    record = {'airport': airport, 'station': station, 'year': year, 'url': url, 'product': 'GHCNh'}
    try:
        get(url, path)
        with duckdb.connect() as conn:
            conn.execute('set threads=1')
            total, invalid = conn.execute('''select count(*), count(*) filter (where
                STATION is distinct from ? or cast(Year as varchar) is distinct from ?)
                from read_parquet(?)''',[station, str(year), str(path)]).fetchone()
            if invalid:
                raise ValueError('Station or year mismatch')
            data = conn.execute('''with obs as (
                select try_cast(DATE as timestamp) obs_utc, wind_speed wind_ms,
                1000*try_cast(visibility as double) visibility_m,
                case when wind_speed_source_code='223' and visibility_source_code='223'
                    and wind_speed_quality_code='1' and visibility_quality_code='1'
                    then 'ghcn_flagged'
                    when wind_speed_source_code='413' and visibility_source_code='413'
                    and wind_speed_report_type in ('FM15','FM16')
                    and visibility_report_type in ('FM15','FM16')
                    and nullif(wind_speed_quality_code,'') is null
                    and nullif(visibility_quality_code,'') is null then 'ghcn_unflagged' end quality_tier
                from read_parquet(?)
            ) select distinct obs_utc,wind_ms,visibility_m,quality_tier from obs
              where quality_tier is not null and year(obs_utc)=?
              and wind_ms between 0 and 100 and visibility_m between 0 and 200000''',
              [str(path),year]).fetchdf()
        # Reject conflicting observations, including discordant classifications at one timestamp.
        before = len(data)
        data = data.drop_duplicates('obs_utc',keep=False).copy()
        data['iata'] = airport
        if data.empty:
            raise ValueError('No observations pass the product-specific screen')
        with path.open('rb') as binary:
            record.update(sha256=hashlib.file_digest(binary,'sha256').hexdigest(), bytes=path.stat().st_size,
                input_rows=total, conflicts_excluded=before-len(data), quality_counts=data.quality_tier.value_counts().to_dict(),
                count=len(data), first=data.obs_utc.min().isoformat(), last=data.obs_utc.max().isoformat(), status='passed')
        return record,data
    except Exception as err:
        return record | {'status': 'unavailable','error': str(err)},None


def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    meta = CACHE / 'stations.csv'
    get(HISTORY, meta)
    stations = pd.read_csv(meta, dtype=str).fillna('')
    selected = stations[stations.ICAO.isin(ICAO) & (stations.END >= '20240101')].copy()
    selected['station'] = selected.USAF + selected.WBAN
    selected = selected.sort_values(['ICAO', 'END', 'BEGIN'], ascending=[True, False, True]).drop_duplicates('ICAO')
    jobs = [(r.ICAO[1:], r.station, year) for r in selected.itertuples() for year in (2024, 2025)]
    registry = CACHE / 'ghcnh-station-list.csv'
    registry_url = f'{GHCN}/doc/{registry.name}'
    get(registry_url,registry)
    newer = pd.read_csv(registry,dtype=str).fillna('')
    registry_pairs = set(zip(newer.ICAO,newer.GHCN_ID))
    candidates = [(r.ICAO,f'USW000{r.WBAN}') for r in selected.itertuples()]
    fresh = [(icao[1:],ident,2026) for icao,ident in candidates if (icao,ident) in registry_pairs]
    if len(fresh)!=len(ICAO):
        raise ValueError('ISD WBAN and GHCNh station registry do not cover the same declared airports')
    logs = []
    frames = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        for log, df in (*executor.map(load_weather, jobs),*executor.map(load_ghcn,fresh)):
            print(log['airport'], log['year'], log['status'], log.get('count', log.get('error')), flush=True)
            logs.append(log)
            if df is not None:
                frames.append(df)
    write_json(ROOT / 'data/manifest/noaa.json', {'station_history': HISTORY,'ghcn_station_registry':registry_url,
        'ghcn_documentation':f'{GHCN}/doc/ghcnh_DOCUMENTATION.pdf','ghcn_source_list':f'{GHCN}/doc/ghcnh-source-list.pdf',
        'files': logs})
    if frames:
        df = pd.concat(frames, ignore_index=True).sort_values(['obs_utc','iata']).drop_duplicates(['iata','obs_utc'])
        temp = ROOT / 'data/warehouse/noaa.tmp'
        temp.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(temp, compression='zstd', index=False)
        temp.replace(temp.with_suffix('.parquet'))


if __name__ == '__main__':
    main()
