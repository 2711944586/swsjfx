"""Check the offline workbench against all chart definitions and core controls."""

from base64 import b64decode
import csv
import json
import re
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / '.build/workbench'
QA = ROOT / '.build/research/editorial'
URL = (SITE / 'workbench.html').as_uri()
READY = '#plot-area[aria-busy=false]'


def open_chart(page, report, ident):
    page.goto(f'{URL}#report={report}&chart={ident}', wait_until='load')
    expect(page.locator('#figure-code')).to_contain_text(ident)
    expect(page.locator(READY)).to_be_visible(timeout=10000)


def surface(page, report, ident, label):
    open_chart(page, report, ident)
    canvas = page.locator('#surface canvas')
    canvas.scroll_into_view_if_needed()
    box = canvas.bounding_box()
    assert box and box['width'] > 270 and box['height'] > 300

    def pixels():
        encoded = canvas.evaluate('node => node.toDataURL().split(",", 2)[1]')
        return Image.open(BytesIO(b64decode(encoded))).convert('RGB')

    before = pixels()
    colors = before.getcolors(before.width * before.height)
    assert colors and len(colors) > 100, ident
    non_bg = ImageChops.difference(before, Image.new('RGB', before.size, before.getpixel((0, 0))))
    x0, y0, x1, y1 = non_bg.getbbox()
    assert x0 > 0 and y0 > 0 and x1 < before.width and y1 < before.height, (ident, non_bg.getbbox())
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 58, y - 25, steps=6)
    page.mouse.up()
    assert ImageChops.difference(before, pixels()).getbbox(), ident
    page.locator('#reset').click()
    assert not ImageChops.difference(before, pixels()).getbbox(), ident
    page.locator('#surface').screenshot(path=QA / f'web-{ident}-{label}.png')
    page.locator('#flat-mode').click()
    expect(page.locator(READY)).to_be_visible()
    expect(page.locator('#plot .hm')).to_be_visible()


def main():
    QA.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(URL)
        catalog = page.evaluate('FLIGHT_EDITION')
        audit=json.loads((QA/'edition-audit.json').read_text(encoding='utf-8'))
        assert len(catalog['charts']) == len(audit['figures']) and len(catalog['reports']) == 5
        expect(page.locator('#opening')).to_be_visible()
        assert page.locator('#airport-photo').evaluate('img => img.complete && img.naturalWidth >= 1000')
        page.locator('[data-airport=dfw]').click()
        expect(page.locator('#airport-code')).to_have_text('DFW')
        page.wait_for_function("document.querySelector('#airport-photo').naturalWidth===1000")
        page.locator('[data-airport=den]').click()
        expect(page.locator('#airport-code')).to_have_text('DEN')
        page.wait_for_function("document.querySelector('#airport-photo').complete && document.querySelector('#airport-photo').naturalWidth===1200")
        page.locator('[data-airport=den84]').click()
        expect(page.locator('#airport-code')).to_have_text('DEN · 1984')
        for code in ('BOS','LAX','SEA','ATL'):
            page.locator(f'[data-airport={code.lower()}]').click()
            expect(page.locator('#airport-code')).to_have_text(code)
            expect(page.locator('#airport-credit')).to_have_attribute('href', re.compile(r'^https://images\.nasa\.gov/details/'))
            page.wait_for_function('code => { const image = document.querySelector("#airport-photo"); return image.src.endsWith(code.toLowerCase()+"-aerial.jpg") && image.complete && image.naturalWidth >= 1200; }', arg=code)
        expect(page.locator('#featured a')).to_have_count(5)
        page.locator('#featured [data-story=D13]').click()
        expect(page.locator('#figure-code')).to_contain_text('D13')
        expect(page.locator('#module-tag')).to_contain_text('03')
        page.locator('[data-story=P23]').click()
        expect(page.locator('#figure-code')).to_contain_text('P23')
        page.locator('#chapter-reader > summary').click()
        expect(page.locator('#reader-nav button[aria-current=true]')).to_contain_text('同机周转')
        page.locator('#reader-nav button').last.click()
        expect(page.locator('#reader-heading')).to_have_text('把回放结果转成可证伪的现场问题')
        expect(page.locator('#reader-anchor')).to_be_hidden()
        page.locator('#reader-nav button').nth(4).press('Enter')
        expect(page.locator('#reader-prose p')).to_have_count(2)
        expect(page.locator('#synthesis-heading')).to_have_text('先确定席位，再决定怎样读预测')
        expect(page.locator('#synthesis-prose p')).to_have_count(2)
        expect(page.locator('#reader-anchor')).to_have_attribute('href','#report=5&chart=P29')
        page.locator('#reader-anchor').click()
        expect(page.locator('#figure-code')).to_contain_text('P29')
        expect(page.locator(READY)).to_be_visible()
        page.locator('#reader-figures').select_option('P32')
        expect(page.locator('#figure-code')).to_contain_text('P32')
        open_chart(page, 5, 'P32')
        expect(page.locator('#opening')).to_be_hidden()
        page.locator('#open-photos').click()
        expect(page.locator('#airport-gallery')).to_be_visible()
        expect(page.locator('#figure-code')).to_contain_text('P32')
        page.locator('#chapter-reader').screenshot(path=QA/'reader-desktop.png')
        page.goto(URL)
        page.screenshot(path=QA/'web-opening-desktop.png')
        assert {x['id'] for x in catalog['charts']} == {p.stem for p in (SITE / 'charts').glob('*.js')}
        for item in catalog['charts']:
            ident = item['id']
            open_chart(page, item['reports'][0], ident)
            graphic = page.locator('#plot .main-svg:visible, #surface canvas:visible').first
            bounds = graphic.bounding_box()
            assert bounds and bounds['width'] >= 500 and bounds['height'] >= 300, (ident, bounds)
            page.locator('[data-view=data]').click()
            assert page.locator('#tbody tr').count() > 0, ident
        open_chart(page, 5, 'P08')
        page.locator('[data-view=data]').click()
        page.locator('#row-next').click()
        expect(page.locator('#row-count')).to_contain_text('2 /')
        page.locator('#row-filter').fill('不存在的搜索值')
        expect(page.locator('#row-count')).to_have_text('无匹配数据')
        page.locator('#reset').click()
        with page.expect_download() as event:
            page.locator('#csv').click()
        data = list(csv.reader(event.value.path().read_text(encoding='utf-8-sig').splitlines()))
        assert len(data) > 300 and all(len(row) == 4 for row in data)

        open_chart(page, 5, 'P38')
        assert page.locator('#plot .scatterlayer .js-fill').count() == 3
        selector=page.locator('#series')
        selector.select_option(label='一对一记录')
        expect(page.locator('#plot .scatterlayer .js-fill')).to_have_count(1)
        page.locator('[data-view=data]').click()
        expect(page.locator('#row-count')).to_contain_text('315 条')

        open_chart(page, 3, 'P11')
        selector = page.locator('#series')
        expect(selector).to_be_visible()
        original = page.evaluate('document.querySelector("#plot").data.length')
        selector.select_option(index=1)
        page.wait_for_function('n => document.querySelector("#plot").data.length < n', arg=original)
        page.locator('#reset').click()
        page.wait_for_function('n => document.querySelector("#plot").data.length === n', arg=original)
        page.locator('#query').fill('S04')
        expect(page.locator('#count')).to_have_text('1 幅')
        page.locator('[data-id=S04]').click()
        expect(page.locator('#figure-code')).to_contain_text('S04')
        page.go_back()
        expect(page.locator('#figure-code')).to_contain_text('P11')
        expect(page.locator(READY)).to_be_visible()
        open_chart(page, 5, 'P19')
        page.locator('#pin').click()
        expect(page.locator('#compare-plot .main-svg').first).to_be_visible()
        page.locator('[data-id=P20]').click()
        expect(page.locator('#compare-title')).to_contain_text('P19')
        expect(page.locator('#figure-code')).to_contain_text('P20')
        expect(page.locator(READY)).to_be_visible()
        selected=page.locator('.figure').bounding_box(); compare=page.locator('#comparison').bounding_box()
        assert abs(selected['y']-compare['y']) < 5 and selected['x']+selected['width'] < compare['x'] + 1
        page.screenshot(path=QA / 'web-compare.png', full_page=True)
        page.locator('#unpin').click()
        expect(page.locator('#comparison')).to_be_hidden()
        open_chart(page, 5, 'P19')
        page.screenshot(path=QA / 'web-desktop.png', full_page=True)
        for ident, report in [('S04', 3), ('M04', 4)]:
            surface(page, report, ident, 'desktop')
        open_chart(page, 4, 'M04')
        page.locator('#pin').click()
        expect(page.locator('#compare-surface canvas')).to_be_visible()
        page.locator('[data-id=M05]').click()
        expect(page.locator('#compare-surface canvas')).to_be_visible()
        page.locator('#unpin').click()
        expect(page.locator('#compare-surface canvas')).to_have_count(0)
        page.set_viewport_size({'width': 390, 'height': 844})
        open_chart(page, 5, 'P23')
        if not page.locator('#chapter-reader').evaluate('el => el.open'):
            page.locator('#chapter-reader > summary').click()
        expect(page.locator('#reader-heading')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        page.locator('#chapter-reader').screenshot(path=QA/'reader-mobile.png')
        page.locator('#chapter-reader > summary').click()
        for ident,panels in [('P10',3),('P24',3),('P35',2)]:
            open_chart(page, 5, ident)
            layout=page.locator('#plot').evaluate('el => el.layout')
            assert all(layout['xaxis'+(str(i) if i>1 else '')]['domain']==[0,1] for i in range(1,panels+1)), ident
            assert all(layout['yaxis'+(str(i) if i>1 else '')]['domain'][0]<layout['yaxis'+(str(i) if i>1 else '')]['domain'][1] for i in range(1,panels+1)), ident
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), ident
        open_chart(page, 5, 'P19')
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        page.screenshot(path=QA / 'web-mobile.png', full_page=True)
        expect(page.locator('#query')).to_be_hidden()
        page.locator('#directory-toggle').click()
        expect(page.locator('#query')).to_be_visible()
        page.locator('#query').fill('P22')
        page.locator('[data-id=P22]').click()
        expect(page.locator('#query')).to_be_hidden()
        expect(page.locator('#figure-code')).to_contain_text('P22')
        expect(page.locator(READY)).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        for ident in ('P05', 'P36'):
            open_chart(page, 5, ident)
            plot = page.locator('#plot')
            assert plot.evaluate('p => p.layout.xaxis4.domain.join()') == '0,1'
            assert plot.evaluate('p => p.layout.yaxis4.domain[1]') == .25
            assert plot.locator('.modebar').count() == 0
            assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
            plot.screenshot(path=QA / f'web-{ident}-mobile.png')
        for ident, report in [('S04', 3), ('M04', 4)]:
            surface(page, report, ident, 'mobile')
        assert not errors, errors[:5]
        page.goto(URL)
        expect(page.locator('#opening')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        page.screenshot(path=QA/'web-opening-mobile.png')
        print(f"PASS: {len(catalog['charts'])} offline charts and tables; photo switch, research links, filtering, CSV, history and 3D at two widths")


if __name__ == '__main__':
    main()
