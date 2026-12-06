"""Browser checks for the research landing page and backward-compatible links."""
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / '.build/workbench'
QA = ROOT / '.build/research/editorial'
URL = (SITE / 'index.html').as_uri()
VIDEO_URL = ('https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/'
             'hf_20260809_132544_b6ef0174-ed95-45ad-9a2f-ccb8acfbdce8.mp4')


def check_carousel(browser):
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.route(VIDEO_URL, lambda route: route.abort())
    page.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
        const stage = document.querySelector('.plate-images');
        if (!stage) return;
        window.photoFrames = [];
        new MutationObserver(() => {
            const img = stage.lastElementChild;
            window.photoFrames.push({key: stage.dataset.photo, at: performance.now(),
                src: img.src, decoded: img.naturalWidth > 0, fading: img.getAnimations().length > 0,
                credit: document.querySelector('.plate-source').textContent});
        }).observe(stage, {attributeFilter: ['data-photo']});
    });""")
    page.goto(URL, wait_until='domcontentloaded')
    stage = page.locator('.plate-images')
    expect(stage).to_have_attribute('data-photo', 'ord')
    page.wait_for_function('window.photoFrames.length === 8', timeout=24000)
    frames = page.evaluate('window.photoFrames')
    assert [f['key'] for f in frames] == ['dfw', 'den', 'den84', 'bos', 'lax', 'sea', 'atl', 'ord']
    for i, frame in enumerate(frames):
        assert frame['decoded'] and frame['fading'] and frame['src'].endswith(f"/{frame['key']}-aerial.jpg"), frame
        assert 1750 <= frame['at'] - (frames[i-1]['at'] if i else 0) <= 2500, frames
    assert '1984' in frames[2]['credit'] and '2021' in frames[-1]['credit']
    toggle = page.locator('.plate-toggle')
    toggle.click()
    expect(toggle).to_have_accessible_name('播放照片轮播')
    page.wait_for_timeout(2200)
    expect(stage).to_have_attribute('data-photo', 'ord')
    toggle.press('Enter')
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


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--use-angle=swiftshader'])
        check_carousel(browser)
        page = browser.new_page(viewport={'width': 1505, 'height': 700})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        # The landing page must also work without access to the video CDN.
        page.route(VIDEO_URL, lambda route: route.abort())
        page.goto(URL)
        page.wait_for_function("!document.documentElement.classList.contains('intro')")
        assert page.locator('video').evaluate_all('(vs) => vs.map(v => v.src)') == [VIDEO_URL] * 3
        for width, height in [(1505, 700), (1440, 900), (1024, 768), (900, 1200),
                              (768, 1024), (600, 800), (390, 844), (320, 568),
                              (844, 390), (568, 320), (480, 320)]:
            page.set_viewport_size({'width': width, 'height': height})
            assert page.evaluate('document.documentElement.scrollWidth === innerWidth && '
                                 'document.documentElement.scrollHeight === innerHeight')
            assert page.locator('h1 .ln').evaluate_all('(lines) => lines.every(el => el.scrollWidth <= el.clientWidth + 1)'), width
            hero = page.locator('.hero').bounding_box()
            assert hero['y'] + hero['height'] <= page.locator('.stats').bounding_box()['y'] + 1, width
            for selector in ['.logo', 'h1', '.sub', '.btn-cta', '.stats']:
                box = page.locator(selector).bounding_box()
                assert box and box['x'] >= 0 and box['y'] >= 0
                assert box['x'] + box['width'] <= width + 1, (width, selector, box)
                assert box['y'] + box['height'] <= height + 1, (height, selector, box)
        page.set_viewport_size({'width': 390, 'height': 844})
        page.locator('.burger').click()
        expect(page.locator('#menu')).to_be_visible()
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
        assert page.evaluate("!document.documentElement.classList.contains('intro') && "
                             "[...document.querySelectorAll('video')].every(v=>v.paused && !v.hasAttribute('autoplay'))")
        expect(page.locator('.plate-toggle')).to_have_accessible_name('播放照片轮播')
        page.wait_for_timeout(2200)
        expect(page.locator('.plate-images')).to_have_attribute('data-photo', 'ord')
        page.locator('.desktop-nav a').last.click()
        expect(page.locator('#airport-gallery')).to_be_visible()
        assert page.url.endswith('#photos')
        assert not errors, errors
        browser.close()
    print('PASS: ordered 2s carousel, crossfades, pause/resume, landing layout, offline fallback, navigation and reduced motion')


if __name__ == '__main__':
    main()
