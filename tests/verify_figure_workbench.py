"""Exercise every figure offline, and report any plot with no rendered data."""

import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
DELIVERY=ROOT
SITE=ROOT/'.build/site'


def main():
    audit=DELIVERY/'docs/audit/figure-registry.json'
    registry=json.loads(audit.read_text(encoding='utf-8'))
    edge=Path(os.environ.get('ProgramFiles(x86)','C:/Program Files (x86)'))/'Microsoft/Edge/Application/msedge.exe'
    launch={'executable_path':str(edge)} if edge.exists() else {}
    qa=ROOT/'.build/qa'; qa.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch(**launch)
        page=browser.new_page(viewport={'width':1360,'height':920},accept_downloads=True)
        page.set_default_timeout(10000)
        errors=[]
        page.on('pageerror',lambda e: errors.append(str(e)))
        page.route('https://**',lambda route:route.abort())
        page.goto((SITE/'index.html').resolve().as_uri()+'#view=atlas&figure=F01')
        results={}
        for rec in registry['figures']:
            fid=rec['图号']
            page.locator('[data-key=figure]').select_option(fid)
            if rec['状态']=='数据不可得/尚未执行':
                assert page.locator('.figure-workbench').count()==0,fid
                continue
            ready=page.wait_for_function("""() => {
              const chart=document.querySelector('.wb-chart');
              const failed=document.querySelector('.wb-status')?.textContent?.includes('失败');
              if(failed)return 'failed';
              if(!chart?.data?.length||!chart.querySelector('.main-svg'))return false;
              return chart.data.map(t=>t.type).join(',');
            }""")
            assert ready.json_value()!='failed',fid
            results[fid]=ready.json_value()
            chart=page.locator('.wb-chart');chart.focus();chart.press('ArrowRight')
            assert page.locator('.wb-result dd').count()>1,fid
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),fid
        breakpoints=[(390,'F20'),(390,'F22'),(390,'F27'),(390,'F48'),(768,'F09')]
        breakpoints.extend((width,fid) for width in (390,1360) for fid in ('F14','F23','F26','F29','F33','F40'))
        for width,fid in breakpoints:
            page.set_viewport_size({'width':width,'height':850})
            page.locator('[data-key=figure]').select_option(fid)
            page.locator('.wb-chart .main-svg').first.wait_for()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'),(width,fid)
            page.locator('.pane').screenshot(path=qa/f'figure-{fid}-{width}.png')
        assert not errors,errors
        print(f'PASS {len(results)} interactive charts, missing-evidence card, exact-row keyboard inspection and mobile breakpoints')


if __name__=='__main__':
    main()
