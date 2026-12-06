'''Browser smoke test of offline and local evidence workflows (requires Playwright).'''

import csv
import argparse
import io
import json
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from serve import Handler, SITE


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',help='Also verify a deployed HTTPS base URL against the local build')
    args=parser.parse_args()
    qa=ROOT/'.build/qa';qa.mkdir(parents=True,exist_ok=True)
    source=json.loads((SITE/'research.json').read_text(encoding='utf-8'))
    snapshot=source['snapshot']
    edge=Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe'
    kw={'executable_path':str(edge)} if edge.exists() else {}
    with sync_playwright() as p, ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        worker=Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            browser=p.chromium.launch(headless=True,**kw)
            page=browser.new_page(viewport={'width':1340,'height':920},accept_downloads=True)
            errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto((SITE/'index.html').resolve().as_uri())
            assert snapshot in page.locator('#snapshot').inner_text()
            page.locator('[data-key=airport]').select_option('ATL')
            assert 'ATL' in page.locator('[data-key=airport]').input_value()
            page.locator('#tab-replay').click()
            page.locator('[data-key=eff]').select_option('0')
            with page.expect_download() as e: page.locator('#export').click()
            report=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
            assert len(report)==3 and all(r['snapshot']==snapshot and float(r['proxy_minutes'])==0 for r in report)
            assert len({r['allocated_minutes'] for r in report})==1
            page.locator('[data-key=eff]').select_option('0.7')
            page.screenshot(path=qa/'web-desktop.png',full_page=True)
            for name in ('coverage','mechanism','operations','weather','ranking','pilot','evidence'):
                page.locator(f'#tab-{name}').click()
                assert page.locator('#page-title').is_visible()
            page.locator('#tab-coverage').click()
            assert page.locator('.matrix .archive').count()==len(source['legacy']['coverage'])
            assert page.locator('.matrix .yes').count()==sum(r['status']=='passed' for r in source['audit'])
            page.locator('#tab-scenes').click()
            page.locator('[data-key=sceneYear]').select_option('2025')
            page.locator('[data-key=sceneAirport]').select_option('ATL')
            carrier=page.locator('[data-key=sceneCarrier] option').nth(1).get_attribute('value')
            page.locator('[data-key=sceneCarrier]').select_option(carrier)
            page.locator('[data-key=scenePeriod]').select_option('2')
            if not page.locator('#export').is_visible():
                page.locator('[data-key=scenePeriod]').select_option('*')
            with page.expect_download() as e: page.locator('#export').click()
            rows=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
            assert rows and all(r['month'].startswith('2025') and r['airport']=='ATL'
                                and r['carrier_dot']==carrier and r['snapshot']==snapshot for r in rows)
            page.locator('#tab-routes').click()
            assert page.locator('tbody tr').count()==len(source['q1']['routes'])
            route=page.locator('path[data-route]').first
            origin,dest=route.get_attribute('data-route').split('/')
            route.focus();route.press('Enter')
            assert page.locator('[data-key=routeOrigin]').input_value()==origin
            assert page.locator('[data-key=routeDestination]').input_value()==dest
            assert page.locator('tbody tr').count()==1
            page.locator('#tab-atlas').click()
            page.locator('[data-key=figure]').select_option('F27')
            page.locator('.wb-chart .scatterlayer path.js-line').first.wait_for()
            page.locator('.wb-chart').focus();page.keyboard.press('ArrowRight')
            assert 'recall' in page.locator('.wb-result').inner_text()
            with page.expect_download() as e: page.get_by_role('button',name='导出筛选 CSV').click()
            curve=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
            assert len(curve)>1000 and all(0<=float(row['recall'])<=1 for row in curve)
            page.get_by_text('出版图预览与完整源表',exact=True).click()
            page.wait_for_function("document.querySelector('.figure-image')?.naturalWidth > 0")
            with page.expect_download() as e: page.get_by_role('link',name='下载源表 CSV').click()
            assert e.value.path().stat().st_size>100
            page.locator('[data-key=figure]').select_option('F22')
            page.get_by_text('六边分箱对照',exact=True).click()
            page.locator('[data-key=hexBand]').select_option('60–119')
            assert page.locator('svg.data-map path').count()>10
            page.locator('#tab-operations').click()
            ops=json.loads((SITE/'opsnet.json').read_text(encoding='utf-8'))
            assert page.locator('tbody tr').count()==144
            page.locator('[data-key=opsAirport]').select_option('ATL')
            assert page.locator('tbody tr').count()==12
            with page.expect_download() as e: page.locator('#export').click()
            ops_rows=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
            assert len(ops_rows)==12 and all(row['airport']=='ATL' and row['snapshot']==snapshot for row in ops_rows)
            page.locator('#tab-weather').click()
            page.locator('[data-key=source]').select_option('t100')
            data=json.loads((SITE/'t100.json').read_text(encoding='utf-8'))
            assert page.locator('tbody tr').count()==len(data['comparison'])
            page.locator('[data-key=source]').select_option('faa')
            assert page.locator('[data-key=faaYear]').input_value()=='2025'
            with page.expect_download() as e: page.locator('#export').click()
            csv_rows=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
            assert len(csv_rows)==12 and all(row['year']=='2025' and row['snapshot']==snapshot for row in csv_rows)
            page.locator('[data-key=source]').select_option('storm')
            page.locator('[data-key=stormAirport]').select_option('ATL')
            page.locator('[data-key=stormYear]').select_option('2025')
            with page.expect_download() as e: page.locator('#export').click()
            storm_rows=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
            assert storm_rows and all(row['airport']=='ATL' and row['start_utc'].startswith('2025') for row in storm_rows)
            page.get_by_role('link',name='F21 事件时点对照').click()
            assert page.locator('[data-key=figure]').input_value()=='F21'
            page.locator('#tab-evidence').click()
            page.locator('#question').fill('可以保证实际节省多少美元？')
            page.get_by_role('button',name='查询证据').click()
            assert '不能给出真实节省' in page.locator('#answer').inner_text()
            assert page.locator('#answer a').get_attribute('href')=='turns.json'
            page.set_viewport_size({'width':390,'height':844})
            for name in ('scenes','routes','atlas'):
                page.locator(f'#tab-{name}').click()
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),name
            page.locator('#tab-ranking').click();page.locator('[data-key=domain]').select_option('joint_2026')
            page.reload();assert page.locator('[data-key=domain]').input_value()=='joint_2026'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=qa/'web-mobile.png',full_page=True)
            page.goto(f'http://127.0.0.1:{server.server_port}/#view=evidence')
            page.locator('#question').fill('同机异机差是多少？');page.get_by_role('button',name='查询证据').click()
            page.locator('#answer a').wait_for(timeout=30000)
            assert snapshot in page.locator('#answer').inner_text()
            assert page.locator('#answer a').get_attribute('href')=='turns.json'
            page.locator('#question').fill('保证实际节省多少美元？');page.get_by_role('button',name='查询证据').click()
            page.locator('#answer a').wait_for(timeout=30000)
            assert '不能给出真实节省' in page.locator('#answer').inner_text()
            page.locator('#tab-scenes').click()
            page.locator('[data-key=sceneYear]').select_option('2025')
            page.locator('[data-key=sceneAirport]').wait_for()
            if args.live:
                import hashlib
                import time
                import requests
                base=args.live.rstrip('/')+'/'
                nonce='?verify='+str(time.time_ns())
                live_url=base+nonce
                for path in ('index.html','assets/figure-workbench.js','figures/F33.csv'):
                    result=requests.get(base+path+nonce,timeout=60)
                    assert result.ok and hashlib.sha256(result.content).digest()==hashlib.sha256((SITE/path).read_bytes()).digest(),path
                assert page.goto(live_url+'#view=scenes&sceneYear=2025',timeout=90000).ok
                page.locator('[data-key=sceneAirport]').select_option('ATL')
                with page.expect_download() as e: page.locator('#export').click()
                rows=list(csv.DictReader(io.StringIO(e.value.path().read_text(encoding='utf-8-sig'))))
                assert rows and all(r['snapshot']==snapshot and r['airport']=='ATL' and r['month'].startswith('2025') for r in rows)
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                page.locator('#tab-atlas').click()
                page.locator('[data-key=figure]').select_option('F22')
                page.locator('.wb-chart .main-svg').first.wait_for()
                page.get_by_text('出版图预览与完整源表',exact=True).click()
                with page.expect_download() as e: page.get_by_role('link',name='下载 SVG').click()
                assert e.value.path().stat().st_size>100
                print(f'PASS deployed page bytes, lazy scenario data, mobile CSV and F22 SVG: {base}')
            assert not errors, errors
            print(f'PASS {snapshot}: 12 offline views, scene filters, routes, figure downloads, CSV, mobile and local Q&A')
        finally:
            server.shutdown();worker.join(3)


if __name__=='__main__':
    main()
