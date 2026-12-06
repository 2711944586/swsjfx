"""Browser checks for the research landing page and backward-compatible links."""
import re
from pathlib import Path
from os import environ

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = Path(environ.get('WORKBENCH_SITE', ROOT / '.build/workbench')).resolve()
QA = Path(environ.get('WORKBENCH_QA', ROOT / '.build/research/editorial')).resolve()
URL = (SITE / 'index.html').as_uri()


def check_carousel(browser):
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
        const stage = document.querySelector('.plate-images');
        if (!stage) return;
        window.photoFrames = [];
        new MutationObserver(() => {
            const img = stage.lastElementChild;
            window.photoFrames.push({key: stage.dataset.photo, at: performance.now(),
                src: img.src, decoded: img.naturalWidth > 0, fading: img.getAnimations().length > 0,
                credit: document.querySelector('.plate-source').textContent,
                captionFades: document.querySelector('.plate-source').getAnimations().length > 0});
        }).observe(stage, {attributeFilter: ['data-photo']});
    });""")
    page.goto(URL, wait_until='domcontentloaded')
    stage = page.locator('.plate-images')
    expect(stage).to_have_attribute('data-photo', 'ord')
    steps = page.locator('.plate-track > span')
    expect(steps).to_have_count(8)
    expect(steps.first).to_have_attribute('data-frame', '')
    expect(page.locator('.stats .stat')).to_have_count(2)
    assert page.locator('.visual-image').inner_text().strip() == ''
    page.wait_for_function('window.photoFrames.length === 8', timeout=24000)
    frames = page.evaluate('window.photoFrames')
    assert [f['key'] for f in frames] == ['dfw', 'den', 'den84', 'bos', 'lax', 'sea', 'atl', 'ord']
    for i, frame in enumerate(frames):
        assert frame['decoded'] and frame['fading'] and frame['captionFades'] and frame['src'].endswith(f"/{frame['key']}-plate.webp"), frame
        assert 1750 <= frame['at'] - (frames[i-1]['at'] if i else 0) <= 2500, frames
    assert '1984' in frames[2]['credit'] and '2021' in frames[-1]['credit']
    toggle = page.locator('.plate-toggle')
    clock = "document.querySelector('.plate-track').getAnimations({subtree:true})[0]"
    page.wait_for_function(clock + '?.currentTime > 500')
    toggle.click()
    expect(toggle).to_have_accessible_name('播放照片轮播')
    page.wait_for_function(clock + '?.playState === \"paused\" && !' + clock + '.pending')
    frozen = page.evaluate(clock + '.currentTime')
    page.wait_for_timeout(2200)
    expect(stage).to_have_attribute('data-photo', 'ord')
    assert page.evaluate(clock + '.currentTime') == frozen
    toggle.press('Enter')
    assert page.evaluate(clock + '.currentTime') >= frozen
    expect(stage).to_have_attribute('data-photo', 'dfw')
    page.locator('.plate-source').focus()
    expect(toggle).to_have_accessible_name('播放照片轮播')
    expect(page.locator('.plate-source')).to_have_attribute('href', re.compile('dallas-fort-worth'))
    page.wait_for_function("document.querySelectorAll('.plate-images img').length === 1")
    QA.mkdir(parents=True, exist_ok=True)
    for width, height in [(1440, 900), (390, 844), (480, 320)]:
        page.set_viewport_size({'width': width, 'height': height})
        for selector in ['.visual-image', '.plate-credit', '.plate-toggle']:
            box = page.locator(selector).bounding_box()
            assert box and box['width'] > 0 and box['height'] > 0, (width, selector)
            assert box['x'] >= 0 and box['x'] + box['width'] <= width + 1, (width, selector, box)
            assert box['y'] >= 0 and box['y'] + box['height'] <= height + 1, (width, selector, box)
        page.screenshot(path=QA / f'landing-carousel-{width}.png')
    assert not errors, errors
    page.close()


def check_first_volume(page):
    for width, height, entry in [(1440, 900, '.btn-cta'), (390, 844, '.btn-menu')]:
        page.set_viewport_size({'width': width, 'height': height})
        page.goto(URL, wait_until='domcontentloaded')
        if entry == '.btn-menu':
            page.locator('.burger').click()
        page.locator(entry).click()
        page.wait_for_url('**/workbench.html#atlas=1')
        expect(page.locator('#reports button[aria-current=true]')).to_contain_text('数据采集')
        first = page.evaluate('FLIGHT_EDITION.reports[1].chapters.flatMap(ch => ch.ids)[0]')
        expect(page.locator('#figure-code')).to_have_text(first)
        expect(page.locator('#chart-list [aria-current=true]')).to_have_attribute('data-id', first)
        expect(page.locator('#plot-area')).to_have_attribute('aria-busy', 'false')


def check_phone_rotation(browser):
    page = browser.new_page(viewport={'width': 390, 'height': 844}, has_touch=True,
                            is_mobile=True, reduced_motion='reduce')
    page.goto(URL)
    notice = page.get_by_role('dialog', name='请横屏浏览')
    expect(notice).to_be_visible()
    assert not page.locator('.btn-cta').evaluate('el => { el.focus(); return document.activeElement === el; }')
    expect(notice.get_by_role('heading')).to_be_in_viewport()
    page.screenshot(path=QA / 'phone-rotate-portrait.png')

    page.set_viewport_size({'width': 844, 'height': 390})
    expect(notice).to_be_hidden()
    expect(page.locator('.btn-cta')).to_be_in_viewport()
    expect(page.locator('.hero-story')).to_be_in_viewport()
    page.screenshot(path=QA / 'phone-rotate-landscape.png')
    page.locator('.btn-cta').tap()
    page.wait_for_url('**/workbench.html#atlas=1')
    expect(page.locator('#figure-code')).not_to_be_empty()
    expect(page.locator('.landscape-notice')).to_be_hidden()
    page.goto(URL)
    page.locator('.hero-story').tap()
    page.wait_for_url('**/workbench.html#report=5&chart=P23')
    expect(page.locator('#figure-code')).to_have_text('P23')

    if (SITE / 'course-reports.html').exists():
        page.set_viewport_size({'width': 390, 'height': 844})
        page.goto((SITE / 'course-reports.html').as_uri() + '#report-03')
        expect(notice).to_be_visible()
        assert not page.locator('header .brand').evaluate('el => { el.focus(); return document.activeElement === el; }')
        page.set_viewport_size({'width': 844, 'height': 390})
        expect(notice).to_be_hidden()
        expect(page.locator('#report-03')).to_be_in_viewport()
    page.close()


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--use-angle=swiftshader'])
        check_phone_rotation(browser)
        check_carousel(browser)
        page = browser.new_page(viewport={'width': 1505, 'height': 700})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        requested = []
        page.on('request', lambda request: requested.append(request.url))
        page.goto(URL)
        page.evaluate('document.fonts.ready')
        assert page.evaluate("['SC', 'SS'].every(family => [...document.fonts].some(face => face.family === family && face.status === 'loaded'))")
        assert any(url.endswith('/noto-ui-sc.woff2') for url in requested)
        assert not any(url.endswith('/noto-sans-sc.woff2') for url in requested)
        assert page.locator('.ambience-video').count() == 1
        expect(page.locator('.plate-images img')).to_have_attribute('src', 'assets/ord-plate.webp')
        backdrop = page.locator('.ambience-video')
        expect(backdrop).to_have_attribute('src', 'assets/landing-ambient.mp4')
        expect(backdrop).to_have_attribute('data-playing', '')
        page.wait_for_function("document.querySelector('.ambience-video').currentTime > 0.1")
        for width, height in [(1505, 700), (1440, 900), (1024, 768), (900, 1200),
                              (768, 1024), (600, 800), (390, 844), (320, 568),
                              (844, 390), (568, 320), (480, 320)]:
            page.set_viewport_size({'width': width, 'height': height})
            assert page.evaluate('document.documentElement.scrollWidth === innerWidth && '
                                 'document.documentElement.scrollHeight === innerHeight')
            assert page.locator('h1 .ln').evaluate_all('(lines) => lines.every(el => el.scrollWidth <= el.clientWidth + 1)'), width
            hero = page.locator('.hero').bounding_box()
            assert hero['y'] + hero['height'] <= page.locator('.stats').bounding_box()['y'] + 1, width
            for selector in ['.logo', 'h1', '.sub', '.hero-story', '.btn-cta', '.stats']:
                box = page.locator(selector).bounding_box()
                assert box and box['x'] >= 0 and box['y'] >= 0
                assert box['x'] + box['width'] <= width + 1, (width, selector, box)
                assert box['y'] + box['height'] <= height + 1, (height, selector, box)
        page.set_viewport_size({'width': 390, 'height': 844})
        page.locator('.burger').click()
        expect(page.locator('#menu')).to_be_visible()
        expect(backdrop).to_have_js_property('paused', True)
        expect(page.locator('#menu .mrow').first).to_be_focused()
        toggles = page.locator('#menu button[aria-controls]')
        toggles.nth(0).click()
        expect(toggles.nth(0)).to_have_attribute('aria-expanded', 'true')
        toggles.nth(1).click()
        expect(toggles.nth(0)).to_have_attribute('aria-expanded', 'false')
        expect(toggles.nth(1)).to_have_attribute('aria-expanded', 'true')
        page.keyboard.press('Escape')
        expect(page.locator('.burger')).to_have_attribute('aria-expanded', 'false')
        expect(page.locator('.burger')).to_be_focused()
        expect(backdrop).to_have_js_property('paused', False)
        page.locator('.burger').click()
        page.set_viewport_size({'width': 1440, 'height': 900})
        expect(page.locator('body')).not_to_have_class('nav-open')
        reports = page.locator('.desktop-nav button').first
        reports.press('ArrowDown')
        expect(page.locator('#reports-drop a').first).to_be_focused()
        page.keyboard.press('Escape')
        expect(reports).to_be_focused()
        reports.click()
        page.locator('#reports-drop a').nth(2).click()
        if (SITE / 'course-reports.html').exists():
            page.wait_for_url('**/course-reports.html#report-03')
            expect(page.locator('#report-03')).to_be_visible()
            page.locator('header a[href="index.html"]').click()
        else:
            expect(page.locator('#module-tag')).to_contain_text('03')
            page.locator('.brand').click()
        page.wait_for_url(URL)
        # Existing links can arrive via either a fresh navigation or a hash change.
        page.goto(URL + '#report=5&chart=P36')
        expect(page.locator('#figure-code')).to_contain_text('P36')
        page.goto(URL)
        page.emulate_media(reduced_motion='reduce')
        page.reload()
        assert page.locator('h1').evaluate("el => getComputedStyle(el).opacity === '1'")
        assert page.locator('.plate-track').evaluate("el => el.getAnimations({subtree:true}).length === 0")
        assert page.locator('.hero').evaluate("el => el.getAnimations({subtree:true}).length === 0")
        assert page.locator('.stats').evaluate("el => getComputedStyle(el, '::before').content === 'none'")
        expect(page.locator('.plate-toggle')).to_have_accessible_name('播放照片轮播')
        page.wait_for_timeout(2200)
        expect(page.locator('.plate-images')).to_have_attribute('data-photo', 'ord')
        assert page.locator('.ambience-video').get_attribute('src') is None
        page.locator('.desktop-nav a').last.click()
        expect(page.locator('#airport-gallery')).to_be_visible()
        assert page.url.endswith('#photos')
        check_first_volume(page)
        assert not errors, errors
        browser.close()
    print('PASS: ordered 2s carousel, crossfades, pause/resume, restored data backdrop, responsive layout, first-volume navigation and reduced motion')


if __name__ == '__main__':
    main()
