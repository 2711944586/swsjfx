"""Check the offline workbench against all chart definitions and core controls."""

from base64 import b64decode
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import csv
import json
import re
from io import BytesIO
from pathlib import Path
from os import environ

from PIL import Image, ImageChops
from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SITE = Path(environ.get('WORKBENCH_SITE', ROOT / '.build/workbench')).resolve()
QA = Path(environ.get('WORKBENCH_QA', ROOT / '.build/research/editorial')).resolve()
URL = (SITE / 'workbench.html').as_uri()
READY = '#plot-area[aria-busy=false]'


def open_chart(page, report, ident):
    scope = 'report' if report == 5 else 'atlas'
    page.goto(f'{URL}#{scope}={report}&chart={ident}', wait_until='load')
    expect(page.locator('#figure-code')).to_contain_text(ident)
    expect(page.locator(READY)).to_be_visible(timeout=10000)


def check_current_directory_row(page):
    active = page.locator('#chart-list [aria-current=true]')
    page.wait_for_function("""() => {
      const el = document.querySelector('#chart-list [aria-current=true]');
      const row = el.getBoundingClientRect();
      const list = el.closest('nav').getBoundingClientRect();
      const chapter = el.closest('details').querySelector('summary').getBoundingClientRect();
      return row.height > 0 && row.top >= Math.max(list.top, chapter.bottom) - 1 &&
             row.bottom <= Math.min(list.bottom, innerHeight) + 1;
    }""")
    heading = page.locator('.chapter-group[data-current] > summary')
    heading.press('Enter')
    expect(page.locator('.chapter-group[data-current]')).to_have_js_property('open', False)
    locate = page.locator('#directory-position')
    expect(locate).to_have_accessible_name(re.compile(r'^定位当前图表 [A-Z]\d{2}'))
    locate.press('Enter')
    expect(active).to_be_focused()
    expect(page.locator('.chapter-group[data-current]')).to_have_js_property('open', True)

    toggle = page.locator('#chapter-index-toggle')
    toggle.press('Enter')
    index = page.locator('#chapter-index')
    expect(index.locator('[aria-current=location]')).to_be_focused()
    expect(page.locator('#chart-list')).to_be_hidden()
    page.keyboard.press('Escape')
    expect(toggle).to_be_focused()
    toggle.press('Enter')
    jump = index.locator('button:not([aria-current])').last
    key = jump.get_attribute('data-index')
    group = page.locator(f'#chart-list details[data-index="{key}"]')
    opened = group.get_attribute('open') is not None
    url = page.url
    jump.press('Enter')
    expect(index).to_be_hidden()
    expect(group).to_have_js_property('open', True)
    expect(group.locator('summary')).to_be_focused()
    assert page.url == url  # Jumping sections does not replace the figure or its history.
    if not opened:
        group.locator('summary').press('Enter')
    locate.press('Enter')
    expect(active).to_be_focused()
    assert active.locator('span').first.evaluate("el => { const r = document.createRange(); r.selectNodeContents(el); return r.getClientRects().length === 1; }")


def choose_airport(page, key):
    choice = page.locator(f'button[data-airport={key}]')
    choice.click()
    expect(choice).to_have_attribute('aria-pressed', 'true')
    page.wait_for_function('key => { const image = document.querySelector("#airport-photo"); '
                           'return image.src.endsWith(key+"-aerial.jpg") && image.complete && image.naturalWidth > 0; }',
                           arg=key)


def check_gallery(page):
    page.goto(URL + '#photos')
    page.reload()
    for selector in ('.opening-copy', '.story-index', '#gallery', '.report-strip', '.workspace'):
        expect(page.locator(selector)).to_be_hidden()
    expect(page.locator('#open-photos')).to_have_attribute('aria-current', 'page')
    for width, height in ((1887, 928), (390, 844), (320, 568), (568, 320)):
        page.set_viewport_size({'width': width, 'height': height})
        choose_airport(page, 'atl')
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth && '
                             'document.documentElement.scrollHeight === innerHeight'), (width, height)
        for selector in ('.photo-stage', '.photo-choices'):
            box = page.locator(selector).bounding_box()
            assert box and box['y'] >= 0 and box['y'] + box['height'] <= height + 1, (width, height, selector, box)
        assert page.locator('.photo-stage').bounding_box()['height'] > 100, (width, height)
        page.locator('button[data-airport=atl]').press('Home')
        expect(page.locator('button[data-airport=ord]')).to_be_focused()
        expect(page.locator('button[data-airport=ord]')).to_have_attribute('aria-pressed', 'true')
        page.screenshot(path=QA / f'photo-gallery-{width}.png')
    page.locator('.workbench-jump').click()
    expect(page.locator(READY)).to_be_visible()
    expect(page.locator('#figure-code')).to_contain_text('P01')
    page.set_viewport_size({'width': 1440, 'height': 1000})


def check_route_loading(browser):
    page = browser.new_page(viewport={'width': 390, 'height': 844})
    requested = []
    page.on('request', lambda request: requested.append(request.url.rsplit('/', 1)[-1].split('?', 1)[0]))
    page.goto(URL + '#photos')
    page.wait_for_function("document.querySelector('#airport-photo').naturalWidth > 0")
    assert not {'catalog.js', 'workbench.js', 'plotly.min.js', 'plotly-basic.min.js', 'three.min.js'} & set(requested)
    expect(page.locator('.workspace')).to_be_hidden()
    page.locator('.workbench-jump').click()
    expect(page.locator(READY)).to_be_visible(timeout=10000)
    assert 'plotly-basic.min.js' in requested and 'plotly.min.js' not in requested
    expect(page.locator('#directory-step')).to_have_text(re.compile(r'^\d+ / \d+$'))
    open_chart(page, 5, 'P36')
    assert 'plotly.min.js' not in requested
    page.close()


def check_photo_retry(browser):
    page = browser.new_page()
    photo_url = '**/assets/dfw-aerial.jpg'
    page.route('**/assets/plotly.min.js', lambda route: route.abort())
    page.route(photo_url, lambda route: route.abort())
    page.goto(URL + '#photos')
    page.locator('button[data-airport=dfw]').click()
    expect(page.locator('#photo-status')).to_contain_text('DFW 照片未载入')
    expect(page.locator('button[data-airport=ord]')).to_have_attribute('aria-pressed', 'true')
    page.unroute(photo_url)
    choose_airport(page, 'dfw')
    expect(page.locator('#photo-status')).to_be_hidden()
    page.close()


def check_motion_loading(browser):
    class SilentHandler(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

    http = ThreadingHTTPServer(('127.0.0.1', 0), partial(SilentHandler, directory=SITE))
    worker = Thread(target=http.serve_forever, daemon=True)
    worker.start()
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    try:
        page.goto(f'http://127.0.0.1:{http.server_port}/workbench.html#report=5&chart=P01')
        expect(page.locator(READY)).to_be_visible()
        height = page.locator(READY).bounding_box()['height']
        deferred = []
        page.route('**/charts/P02.js', lambda route: deferred.append(route))
        assert page.locator('#next').evaluate("""button => {
          button.click(); const notice = document.querySelector('#loading');
          return !notice.hidden && !notice.hasAttribute('data-visible');
        }""")
        expect(page.locator('#loading')).to_have_attribute('data-visible', '')
        expect(page.locator('#plot')).to_have_js_property('inert', True)
        assert page.locator('#plot-area').bounding_box()['height'] == height
        deferred[0].continue_()
        expect(page.locator(READY)).to_be_visible()
        expect(page.locator('#loading')).to_be_hidden()
        assert page.locator('#plot').evaluate('el => el.getAnimations().length > 0')
        page.emulate_media(reduced_motion='reduce')
        page.locator('#prev').click()
        expect(page.locator(READY)).to_be_visible()
        assert page.locator('#plot').evaluate('el => el.getAnimations().length === 0')
        # A foreground click can consume an in-flight idle request without a duplicate download.
        page.goto(f'http://127.0.0.1:{http.server_port}/workbench.html#atlas=1&chart=P02')
        warm = []
        page.route('**/charts/E02.js', lambda route: warm.append(route))
        page.wait_for_function("document.querySelector('script[src$=\"E02.js\"]')?.fetchPriority === 'low'")
        page.locator('#next').click()
        expect(page.locator('#loading')).to_have_attribute('data-visible', '')
        assert len(warm) == 1
        warm[0].continue_()
        expect(page.locator(READY)).to_be_visible()
        expect(page.locator('#figure-code')).to_have_text('E02')
    finally:
        page.close()
        http.shutdown()
        http.server_close()
        worker.join()


def check_volume_continuation(browser):
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    open_chart(page, 1, 'P02')
    orders = page.evaluate('Object.values(FLIGHT_EDITION.reports).map(r => r.chapters.flatMap(c => c.ids))')
    onward = page.locator('#continue-volume')
    expect(onward).to_be_hidden()
    for i, order in enumerate(orders[:-1], 1):
        open_chart(page, i, order[-1])
        expect(page.locator('#next')).to_be_disabled()
        expect(onward).to_be_visible()
        if i == 1:
            page.locator('#query').fill(order[-1]); expect(onward).to_be_hidden()
            page.locator('#query').fill(''); expect(onward).to_be_visible()
            onward.screenshot(path=QA / 'continue-next-volume.png')
        route = f"#{'report' if i == 4 else 'atlas'}={i+1}&chart={orders[i][0]}"
        expect(onward).to_have_attribute('href', route)
        onward.click()
        expect(page.locator(READY)).to_be_visible()
        assert page.url.endswith(route)
        expect(page.locator('#figure-title')).to_be_focused()
        expect(page.locator('#figure-code')).to_have_text(orders[i][0])
        page.go_back()
        expect(page.locator(READY)).to_be_visible()
        expect(page.locator('#figure-code')).to_have_text(order[-1])
    open_chart(page, 5, orders[-1][-1])
    expect(onward).to_be_hidden()
    page.close()


def mobile_portrait_layout(browser, **options):
    # Keep testing the pre-existing narrow layouts below the phone orientation prompt.
    page = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True,
                            is_mobile=True, **options)
    page.route('**/assets/landscape.js', lambda route: route.fulfill(body='', content_type='application/javascript'))
    return page


def check_phone_rotation(browser):
    page = browser.new_page(viewport={'width': 320, 'height': 568}, has_touch=True,
                            is_mobile=True, reduced_motion='reduce')
    open_chart(page, 1, 'P02')
    notice = page.get_by_role('dialog', name='请横屏浏览')
    expect(notice).to_be_visible()
    assert not page.locator('#directory-toggle').evaluate('el => { el.focus(); return document.activeElement === el; }')
    page.keyboard.press('Escape')
    expect(notice).to_be_visible()
    page.set_viewport_size({'width': 568, 'height': 320})
    expect(notice).to_be_hidden()
    page.locator('#enlarge-plot').tap()
    zoom = page.locator('#plot-dialog')
    expect(zoom).to_be_visible()
    page.locator('#plot').evaluate('node => { window.rotatingPlot = node; }')
    page.set_viewport_size({'width': 320, 'height': 568})
    expect(notice).to_be_visible()
    page.keyboard.press('Escape')
    expect(notice).to_be_visible()
    page.set_viewport_size({'width': 568, 'height': 320})
    expect(notice).to_be_hidden()
    expect(zoom).to_be_visible()
    expect(page.locator('#zoom-close')).to_be_focused()
    assert zoom.locator('#plot').evaluate('node => node === window.rotatingPlot')
    page.locator('#zoom-close').tap()
    expect(zoom).to_be_hidden()
    expect(page.locator('#figure-code')).to_have_text('P02')
    page.close()


def check_landscape_chart_first(browser):
    for width, height in ((568, 320), (844, 390)):
        page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=True,
                                is_mobile=True, reduced_motion='reduce')
        open_chart(page, 5, 'P23')
        expect(page.locator('#directory-toggle')).to_be_in_viewport()
        expect(page.locator('#directory-panel')).to_be_hidden()
        expect(page.locator('#figure-title')).to_be_in_viewport(ratio=1)
        plot = page.locator('#plot')
        expect(plot).to_be_in_viewport(ratio=.9)
        position = page.locator('#figure-position')
        first, total = map(int, position.inner_text().split('/'))

        def tap_point(index):
            dot = plot.locator('.scatterlayer .point').nth(index).bounding_box()
            assert 0 < dot['y'] and dot['y'] + dot['height'] < height
            page.touchscreen.tap(dot['x'] + dot['width'] / 2, dot['y'] + dot['height'] / 2)

        scroll = page.evaluate('scrollY')
        tap_point(0)
        picked = page.locator('#picked')
        expect(picked).to_be_in_viewport(ratio=1)
        expect(picked).to_contain_text('47.1081')
        expect(picked).to_contain_text('百分点')
        expect(picked).to_contain_text('46.6188–47.7172')
        assert page.evaluate('scrollY') == scroll
        tap_point(4)
        expect(picked).to_contain_text('18.1515')
        page.screenshot(path=QA / f'landscape-readout-{width}.png')
        page.locator('#clear-pick').tap()
        expect(picked).to_be_hidden()
        page.locator('#next').tap()
        expect(position).to_have_text(f'{first+1} / {total}')
        expect(page.locator('#figure-code')).to_have_text('P24')
        expect(page.locator('#enlarge-plot')).to_be_in_viewport()
        page.locator('#enlarge-plot').tap()
        expect(page.locator('#plot-dialog #plot')).to_be_visible()
        page.locator('#zoom-close').tap()
        expect(page.locator('#plot-dialog')).to_be_hidden()
        page.close()


def check_mobile_detail(browser):
    page = mobile_portrait_layout(browser)
    dialog, open_button = page.locator('#plot-dialog'), page.locator('#enlarge-plot')
    open_chart(page, 1, 'P02')
    page.locator('#plot').evaluate("""async el => {
      window.originalPlot = el;
      const a = el._fullLayout.xaxis;
      if (a.type === 'linear' || a.type === 'category') {
        const [start,end] = a.range; await Plotly.relayout(el, {'xaxis.range':[start+(end-start)*.1,end]});
      }
      window.originalRange = el._fullLayout.xaxis.range.join('|');
    }""")
    before_scroll = open_button.evaluate('el => { el.scrollIntoView({block:"center"}); return scrollY; }')
    open_button.tap()
    expect(dialog).to_be_visible()
    expect(page.locator('#zoom-close')).to_be_focused()
    page.wait_for_function("originalPlot._fullLayout.width >= 550")
    assert dialog.locator('#plot').evaluate("el => el === originalPlot && el._fullLayout.xaxis.range.join('|') === originalRange")
    assert page.locator('#zoom-scroll').evaluate('el => el.scrollWidth > el.clientWidth')
    cell = page.locator('#plot .nsewdrag').first
    box = cell.bounding_box()
    assert box
    page.touchscreen.tap(box['x'] + 110, box['y'] + box['height'] * .45)
    picked = dialog.locator('#picked-text')
    expect(picked).to_contain_text('已收录')
    assert page.locator('#plot').bounding_box()['height'] >= 680
    pan = page.get_by_role('slider', name='图表水平位置')
    expect(pan).to_be_visible()
    box = pan.bounding_box()
    page.touchscreen.tap(box['x'] + box['width'] - 4, box['y'] + box['height'] / 2)
    page.wait_for_function("document.querySelector('#zoom-scroll').scrollLeft > 60")
    pan.press('Home')
    page.wait_for_function("document.querySelector('#zoom-scroll').scrollLeft === 0")
    readout = picked.inner_text()
    page.screenshot(path=QA / 'mobile-chart-expanded.png', animations='disabled')
    page.keyboard.press('Escape')
    expect(dialog).to_be_hidden()
    expect(open_button).to_be_focused()
    page.wait_for_function("originalPlot._fullLayout.width < 390")
    assert abs(page.evaluate('scrollY') - before_scroll) < 3
    assert page.locator('#plot-slot #plot').evaluate("el => el === originalPlot && el._fullLayout.xaxis.range.join('|') === originalRange")
    expect(page.locator('#plot-slot #picked-text')).to_have_text(readout)
    page.locator('#clear-pick').tap()
    expect(page.locator('#picked')).to_be_hidden()

    page.set_viewport_size({'width': 320, 'height': 568})
    open_chart(page, 5, 'S04')
    canvas = page.locator('#surface canvas')
    canvas.evaluate('el => window.originalCanvas = el')
    open_button.tap()
    box = dialog.locator('canvas').bounding_box()
    assert box and box['height'] >= 400
    page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    lock = page.locator('#surface .surface-readout[data-locked]')
    expect(lock).to_be_visible()
    readout = lock.inner_text()
    page.screenshot(path=QA / 'mobile-surface-expanded.png', animations='disabled')
    page.locator('#zoom-close').tap()
    expect(dialog).to_be_hidden()
    assert canvas.evaluate('el => el === originalCanvas')
    expect(lock).to_have_text(readout)
    open_button.tap()
    page.locator('#zoom-reset').tap()
    expect(lock).to_have_count(0)
    page.set_viewport_size({'width': 568, 'height': 320})
    expect(page.locator('#zoom-close')).to_be_in_viewport()
    expect(lock).to_have_count(0)
    expect(canvas).to_be_in_viewport(ratio=.98)
    page.locator('#zoom-close').tap()
    page.close()


def check_unified_directory_and_tools(browser):
    page = mobile_portrait_layout(browser, accept_downloads=True, reduced_motion='reduce')
    open_chart(page, 1, 'P02')
    bar = page.locator('#directory-toggle')
    expect(bar).to_have_accessible_name(re.compile(r'图表目录：数据采集，产品范围与时间边界，P02'))
    expect(page.locator('#report-strip')).to_be_hidden()
    expect(page.locator('#reports')).to_be_hidden()
    bar.tap()
    expect(page.locator('#directory-volumes #reports')).to_be_visible()
    page.screenshot(path=QA / 'unified-directory-390.png', animations='disabled')
    page.locator('#reports button').nth(1).tap()
    expect(bar).to_have_attribute('aria-expanded', 'true')
    expect(page.locator('#directory-volume')).to_have_text('预处理')
    expect(page.locator('#figure-code')).to_have_text('B07')
    page.locator('#query').fill('B03')
    page.locator('#chart-list [data-id=B03]').tap()
    expect(bar).to_have_attribute('aria-expanded', 'false')
    expect(page.locator('#figure-title')).to_be_focused()
    expect(page.locator(READY)).to_be_visible()
    assert page.locator('#plot-slot').bounding_box()['y'] < page.locator('.notes').bounding_box()['y']
    menu = page.locator('#figure-more summary')
    expect(page.locator('#share')).to_be_hidden()
    menu.press('Enter')
    expect(page.locator('#share')).to_be_visible()
    page.locator('#share').focus()
    page.keyboard.press('Escape')
    expect(menu).to_be_focused()
    menu.tap()
    with page.expect_download() as downloaded:
        page.locator('#download-figure').tap()
    assert downloaded.value.suggested_filename == 'flight-B03.csv'
    menu.tap()
    page.locator('#open-figure-source').tap()
    expect(page.locator('#figure-provenance')).to_have_js_property('open', True)
    expect(page.locator('#figure-provenance summary')).to_be_focused()
    page.set_viewport_size({'width': 320, 'height': 568})
    bar.tap()
    assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
    page.set_viewport_size({'width': 1440, 'height': 900})
    expect(page.locator('#report-strip #reports')).to_be_visible()
    expect(bar).to_be_hidden()
    page.close()


def check_same_slot_compare(browser):
    page = mobile_portrait_layout(browser, reduced_motion='reduce')
    open_chart(page, 1, 'P02')
    page.locator('#pin').tap()
    expect(page.locator('#pane-pinned')).to_be_enabled()
    open_chart(page, 2, 'B03')

    def select_cell(node):
        drag = node.locator('.nsewdrag').first
        drag.scroll_into_view_if_needed()
        box = drag.bounding_box()
        page.touchscreen.tap(box['x'] + box['width'] * .57, box['y'] + box['height'] * .7)

    def set_range(node):
        return node.evaluate("""async el => {
          const x = el._fullLayout.xaxis, [min,max] = x.range;
          if (x.type === 'linear' || x.type === 'category') {
            await Plotly.relayout(el, {'xaxis.range':[min+(max-min)*.12,max]});
          }
          return el._fullLayout.xaxis.range.join('|');
        }""")

    primary, compare = page.locator('#plot'), page.locator('#compare-plot')
    primary.evaluate('el => window.primaryNode=el')
    compare.evaluate('el => window.compareNode=el')
    p_range = set_range(primary)
    select_cell(primary)
    expect(page.locator('#picked')).to_be_visible()
    p_text = page.locator('#picked-text').inner_text()
    page.locator('#compare-switch').scroll_into_view_if_needed()
    page.locator('#pane-pinned').tap()
    expect(page.locator('#current-stage')).to_have_js_property('inert', True)
    expect(compare).to_be_visible()
    assert abs(primary.bounding_box()['y'] - compare.bounding_box()['y']) <= 1
    c_range = set_range(compare)
    select_cell(compare)
    expect(page.locator('#compare-picked')).to_be_visible()
    c_text = page.locator('#compare-picked-text').inner_text()
    page.locator('#enlarge-plot').tap()
    expect(page.locator('#plot-dialog #compare-plot')).to_be_visible()
    expect(page.locator('#plot-dialog #compare-picked-text')).to_have_text(c_text)
    page.locator('#zoom-close').tap()
    page.locator('#pane-current').tap()
    assert primary.evaluate('el => el === primaryNode')
    assert primary.evaluate("el => el._fullLayout.xaxis.range.join('|')") == p_range
    expect(page.locator('#picked-text')).to_have_text(p_text)
    page.locator('#pane-pinned').tap()
    assert compare.evaluate('el => el === compareNode')
    assert compare.evaluate("el => el._fullLayout.xaxis.range.join('|')") == c_range
    expect(page.locator('#compare-picked-text')).to_have_text(c_text)
    page.locator('#figure').evaluate('el => el.scrollIntoView({block:"start"})')
    page.screenshot(path=QA / 'mobile-comparison-390.png', animations='disabled')
    page.set_viewport_size({'width': 1440, 'height': 900})
    expect(page.locator('#main > #comparison')).to_be_visible()
    expect(primary).to_be_visible()
    assert compare.evaluate('el => el === compareNode')
    page.locator('#unpin').click()
    expect(page.locator('#comparison')).to_be_hidden()
    page.close()


def check_course_pdf_index(browser):
    page = browser.new_page()
    for number, key, page_number in ((1,'E02',5),(2,'B07',6),(3,'D13',28),(4,'M04',19)):
        open_chart(page, number, key)
        status = page.evaluate("""() => ({index: COURSE_PDF_INDEX, files: REPORT_FILES,
          orders: Object.fromEntries(Object.entries(FLIGHT_EDITION.reports).map(([n,r])=>[n,r.chapters.flatMap(c=>c.ids)]))})""")
        index = status['index'][str(number)]
        assert set(index['charts']) == set(status['orders'][str(number)])
        assert index['charts'][key]['page'] == page_number and index['charts'][key]['figure']
        page.locator('#figure-provenance summary').click()
        link = page.locator('#figure-pdf-ref')
        if index['sha256'] == status['files'][str(number)]['sha256']:
            expect(link).to_have_attribute('href', f'publication/{number:02}.pdf#page={page_number}')
            expect(link).to_contain_text('报告原图')
        else:
            expect(link).to_be_hidden()  # A different PDF edition must not get a stale page link.
    open_chart(page, 1, 'P02')
    page.locator('#figure-provenance summary').click()
    if page.evaluate('COURSE_PDF_INDEX[1].sha256 === REPORT_FILES[1].sha256'):
        expect(page.locator('#figure-pdf-ref')).to_have_attribute('href', 'publication/01.pdf#page=7')
        expect(page.locator('#figure-pdf-ref')).to_contain_text('报告相关论述')
    page.evaluate("REPORT_FILES[1].sha256 = '0'.repeat(64)")
    open_chart(page, 1, 'E02')
    page.locator('#figure-provenance summary').click()
    expect(page.locator('#figure-pdf-ref')).to_be_hidden()
    page.close()


def check_added_report_charts(browser):
    page = browser.new_page(viewport={'width': 1440, 'height': 1000}, reduced_motion='reduce')
    inputs = {'E14': '01-03', 'E15': '01-17', 'E16': '02-16', 'E17': '03-30', 'E18': '04-23'}
    for key, source in inputs.items():
        number = int(source[:2])
        open_chart(page, number, key)
        page.locator('#figure-provenance summary').click()
        expect(page.locator('#figure-stage-ref')).to_have_attribute('href', f'course-reports.html#{source}')
        if page.evaluate('(n) => COURSE_PDF_INDEX[n].sha256 === REPORT_FILES[n].sha256', number):
            expect(page.locator('#figure-pdf-ref')).to_contain_text('报告原图')
        if not page.evaluate('(key) => Object.hasOwn(FLIGHT_EDITION.figureRefs, key)', key):
            continue
        open_chart(page, 5, key)
        page.locator('#figure-provenance summary').click()
        expect(page.locator('#figure-stage-ref')).to_have_attribute('href', f'course-reports.html#final-{source}')
        link = page.locator('#figure-pdf-ref')
        expect(link).to_have_attribute('href', re.compile(r'^publication/05\.pdf#nameddest=figure\.F\.\d+$'))
        mark = page.locator('#plot .barlayer .point path' if key == 'E14' else '#plot .scatterlayer .point').first
        mark.hover(force=True)  # Plotly dispatches pointer events on its drag layer.
        expect(page.locator('#plot .hoverlayer .hovertext')).to_be_visible()
        mark.click(force=True)
        expect(page.locator('#picked')).to_be_visible()
        page.locator('[data-view=data]').click()
        expect(page.locator('#tbody')).to_contain_text('105' if key == 'E14' else '流程')
    page.close()

    phone = browser.new_page(viewport={'width': 568, 'height': 320}, has_touch=True,
                             is_mobile=True, reduced_motion='reduce')
    open_chart(phone, 2, 'E16')
    phone.locator('#enlarge-plot').tap()
    expect(phone.locator('#plot-dialog')).to_be_visible()
    phone.set_viewport_size({'width': 320, 'height': 568})
    notice = phone.get_by_role('dialog', name='请横屏浏览')
    expect(notice).to_be_visible()
    phone.set_viewport_size({'width': 568, 'height': 320})
    expect(notice).to_be_hidden()
    expect(phone.locator('#plot-dialog')).to_be_visible()
    phone.locator('#zoom-close').tap()
    expect(phone.locator('#figure-code')).to_have_text('E16')
    phone.close()


def check_interruptible_photo_fade(browser):
    page = browser.new_page()
    page.goto(URL + '#photos')
    page.evaluate("""async () => {
      await Promise.all(['dfw','atl'].map(async key => {
        const photo = new Image(); photo.src = `assets/${key}-aerial.jpg`; await photo.decode();
      }));
      document.querySelector('[data-airport=dfw]').click();
      while (document.querySelector('#airport-photo').dataset.photoLayer !== 'dfw') {
        await new Promise(requestAnimationFrame);
      }
      document.querySelector('[data-airport=atl]').click();
    }""")
    expect(page.locator('#airport-photo')).to_have_attribute('data-photo-layer', 'atl')
    assert page.locator('.photo-stage img').count() >= 2
    page.emulate_media(reduced_motion='reduce')
    expect(page.locator('.photo-stage img')).to_have_count(1)
    expect(page.locator('[data-airport=atl]')).to_have_attribute('aria-pressed', 'true')
    page.close()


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
        check_photo_retry(browser)
        check_route_loading(browser)
        check_motion_loading(browser)
        check_volume_continuation(browser)
        check_phone_rotation(browser)
        check_landscape_chart_first(browser)
        check_mobile_detail(browser)
        check_unified_directory_and_tools(browser)
        check_same_slot_compare(browser)
        check_course_pdf_index(browser)
        check_added_report_charts(browser)
        check_interruptible_photo_fade(browser)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(URL)
        page.wait_for_function('Boolean(window.FLIGHT_EDITION)')
        catalog = page.evaluate('FLIGHT_EDITION')
        audit=json.loads((ROOT/'.build/research/editorial/edition-audit.json').read_text(encoding='utf-8'))
        assert {x['id'] for x in catalog['charts']} == {x['ident'] for x in audit['figures']} | {'E14','E15','E16','E17','E18'}
        assert len(catalog['reports']) == 5
        expect(page.locator('#opening')).to_be_visible()
        page.wait_for_function("() => {const image=document.querySelector('#airport-photo'); return image.complete && image.naturalWidth >= 950}")
        page.locator('[data-airport=dfw]').click()
        expect(page.locator('#airport-code')).to_have_text('DFW')
        page.wait_for_function("document.querySelector('#airport-photo').naturalWidth===1000")
        page.locator('[data-airport=den]').click()
        expect(page.locator('#airport-code')).to_have_text('DEN')
        page.wait_for_function("document.querySelector('#airport-photo').complete && document.querySelector('#airport-photo').naturalWidth===1200")
        page.locator('[data-airport=den84]').click()
        expect(page.locator('#airport-code')).to_have_text('DEN · 1984')
        choose_airport(page, 'den84')
        for code in ('BOS','LAX','SEA','ATL'):
            page.locator(f'[data-airport={code.lower()}]').click()
            expect(page.locator('#airport-code')).to_have_text(code)
            expect(page.locator('#airport-credit')).to_have_attribute('href', re.compile(r'^https://images\.nasa\.gov/details/'))
            page.wait_for_function('code => { const image = document.querySelector("#airport-photo"); return image.src.endsWith(code.toLowerCase()+"-aerial.jpg") && image.complete && image.naturalWidth >= 1200; }', arg=code)
        expect(page.locator('#featured a')).to_have_count(5)
        assert page.locator('#featured img,.workspace img').count() == 0
        course_url = page.evaluate("window.courseReportURL?.(3,'D13')")
        page.locator('#featured [data-report="3"]').click()
        expect(page.locator('#figure-code')).to_contain_text('P05')
        expect(page.locator('#module-tag')).to_contain_text('03')
        assert page.url.endswith('#atlas=3')
        if course_url:
            page.goto(f'{URL}#report=3&chart=D13')
            page.wait_for_url(f'**/{course_url}')
        page.goto(URL)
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
        expect(page.locator('.workspace')).to_be_hidden()
        assert page.url.endswith('#photos')
        page.locator('.workbench-jump').click()
        expect(page.locator('#figure-code')).to_contain_text('P32')
        expect(page.locator(READY)).to_be_visible()
        page.locator('#chapter-reader').screenshot(path=QA/'reader-desktop.png')
        check_gallery(page)
        # Every figure must render on its real interactive route without disabling the publication redirects.
        page.goto(URL)
        page.reload()
        page.screenshot(path=QA/'web-opening-desktop.png')
        assert {x['id'] for x in catalog['charts']} == {p.stem for p in (SITE / 'charts').glob('*.js')}
        ids = set()
        for n, report in catalog['reports'].items():
            expected = [key for chapter in report['chapters'] for key in chapter['ids']]
            open_chart(page, int(n), expected[0])
            assert page.locator('#chart-list .chart-link').evaluate_all('(rows) => rows.map(row => row.dataset.id)') == expected
            assert len(expected) == len(set(expected))
            expect(page.locator('#prev')).to_be_disabled()
            page.locator('#next').click()
            expect(page.locator('#figure-code')).to_contain_text(expected[1])
            expect(page.locator('#directory-step')).to_have_text(f'2 / {len(expected)}')
            ids.update(expected)
        assert ids == {chart['id'] for chart in catalog['charts']}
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

        open_chart(page, 5, 'P11')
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
        current_group = page.locator('.chapter-group[data-current]')
        expect(page.locator('.chapter-group[open]')).to_have_count(1)
        expect(current_group).to_have_js_property('open', True)
        expect(current_group.locator('[aria-current=true]')).to_have_attribute('data-id', 'P19')
        expect(page.locator('#kind')).to_be_hidden()
        page.locator('#kind-toggle').press('Enter')
        page.locator('#kind').select_option(index=1)
        expect(page.locator('#kind-toggle')).to_have_attribute('data-filtered', '')
        page.locator('#kind').select_option('')
        page.locator('#kind-toggle').press('Enter')
        first_chapter = page.locator('.chapter-group').first
        first_chapter.locator('summary').press('Enter')
        expect(first_chapter).to_have_js_property('open', True)
        first_chapter.locator('summary').press('Enter')
        expect(first_chapter).to_have_js_property('open', False)
        expect(page.locator('#total-records')).to_be_hidden()
        page.locator('.report-overview > summary').click()
        expect(page.locator('#total-records')).to_be_visible()
        page.locator('.report-overview > summary').click()
        expect(page.locator('#related button').first).to_be_hidden()
        page.locator('#related-detail > summary').click()
        expect(page.locator('#related button').first).to_be_visible()
        page.locator('#related-detail > summary').click()
        page.screenshot(path=QA / 'web-desktop.png', full_page=True)
        open_chart(page, 5, 'P36')
        page.evaluate('scrollTo(0,0)')
        check_current_directory_row(page)
        for ident, report in [('S04', 5)]:
            surface(page, report, ident, 'desktop')
        if course_url:
            page.goto(URL+'?verify=course-route#report=4&chart=M04')
            page.wait_for_url('**/course-reports.html#04-16')
            expect(page.locator('[id="04-16"] img')).to_have_attribute('src', re.compile(r'/04-16\.svg$'))
        open_chart(page, 5, 'M04')
        page.locator('#pin').click()
        expect(page.locator('#compare-surface canvas')).to_be_visible()
        next_chart = page.locator('[data-id=M05]')
        next_chart.evaluate("el => { const group = el.closest('details'); if (group) group.open = true; }")
        next_chart.click()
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
        panel = page.locator('#directory-panel').bounding_box()
        assert panel and panel['y'] + panel['height'] <= 844, panel
        page.screenshot(path=QA / 'directory-touch.png')
        check_current_directory_row(page)
        page.evaluate('scrollTo(0,0)')
        page.locator('.masthead').click(position={'x': 3, 'y': 4})
        expect(page.locator('#query')).to_be_hidden()
        page.locator('#directory-toggle').click()
        page.locator('#query').fill('no-such-chart')
        expect(page.locator('#count')).to_have_text('0 幅')
        page.locator('.directory-empty button').press('Enter')
        expect(page.locator('#query')).to_be_focused()
        expect(page.locator('#query')).to_have_value('')
        page.keyboard.press('Escape')
        expect(page.locator('#directory-toggle')).to_be_focused()
        expect(page.locator('#query')).to_be_hidden()
        page.locator('#directory-toggle').press('Enter')
        page.locator('#query').fill('P22')
        page.locator('[data-id=P22]').click()
        expect(page.locator('#query')).to_be_hidden()
        expect(page.locator('#figure-code')).to_contain_text('P22')
        expect(page.locator('#directory-current')).to_have_text('P22')
        expect(page.locator('#figure-title')).to_be_focused()
        expect(page.locator(READY)).to_be_visible()
        assert page.locator('#figure-title').bounding_box()['y'] >= page.locator('.sidebar').bounding_box()['y'] + 48
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        for ident in ('P05', 'P36'):
            open_chart(page, 5, ident)
            plot = page.locator('#plot')
            assert plot.evaluate('p => p.layout.xaxis4.domain.join()') == '0,1'
            assert plot.evaluate('p => p.layout.yaxis4.domain[1]') == .25
            assert plot.locator('.modebar').count() == 0
            assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
            plot.screenshot(path=QA / f'web-{ident}-mobile.png')
        for ident, report in [('S04', 5)]:
            surface(page, report, ident, 'mobile')
        assert not errors, errors[:5]
        page.goto(URL)
        expect(page.locator('#opening')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth === innerWidth')
        page.screenshot(path=QA/'web-opening-mobile.png')
        print(f"PASS: {len(catalog['charts'])} offline charts and tables; photo switch, research links, chapter jumps, filtering, CSV, history, cross-volume links, prefetch reuse, unified mobile navigation, independent comparison, PDF pinpointing and live enlargement")


if __name__ == '__main__':
    main()
