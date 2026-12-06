"""Browser checks for the research landing page and backward-compatible links."""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / '.build/workbench'
URL = (SITE / 'index.html').as_uri()
VIDEO_URL = ('https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/'
             'hf_20260809_132544_b6ef0174-ed95-45ad-9a2f-ccb8acfbdce8.mp4')


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--use-angle=swiftshader'])
        page = browser.new_page(viewport={'width': 1505, 'height': 700})
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        # The landing page must also work without access to the video CDN.
        page.route(VIDEO_URL, lambda route: route.abort())
        page.goto(URL)
        page.wait_for_function("!document.documentElement.classList.contains('intro')")
        assert page.locator('video').evaluate_all('(vs) => vs.map(v => v.src)') == [VIDEO_URL] * 3
        for width, height in [(1505, 700), (1440, 900), (1024, 768), (900, 1200),
                              (768, 1024), (600, 800), (390, 844), (320, 568), (844, 390)]:
            page.set_viewport_size({'width': width, 'height': height})
            assert page.evaluate('document.documentElement.scrollWidth === innerWidth && '
                                 'document.documentElement.scrollHeight === innerHeight')
            for selector in ['.logo', 'h1', '.sub', '.btn-cta', '.stats']:
                box = page.locator(selector).bounding_box()
                assert box and box['x'] >= 0 and box['y'] >= 0
                assert box['x'] + box['width'] <= width + 1, (width, selector, box)
                assert box['y'] + box['height'] <= height + 1, (height, selector, box)
        page.set_viewport_size({'width': 390, 'height': 844})
        page.locator('.burger').click()
        expect(page.locator('#menu')).to_be_visible()
        toggles = page.locator('#menu button[aria-controls]')
        toggles.nth(0).click()
        expect(toggles.nth(0)).to_have_attribute('aria-expanded', 'true')
        toggles.nth(1).click()
        expect(toggles.nth(0)).to_have_attribute('aria-expanded', 'false')
        expect(toggles.nth(1)).to_have_attribute('aria-expanded', 'true')
        page.keyboard.press('Escape')
        expect(page.locator('.burger')).to_have_attribute('aria-expanded', 'false')
        page.locator('.burger').click()
        page.set_viewport_size({'width': 1440, 'height': 900})
        expect(page.locator('body')).not_to_have_class('nav-open')
        page.locator('.desktop-nav button').first.click()
        page.locator('#reports-drop a').nth(2).click()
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
        page.locator('.desktop-nav a').last.click()
        expect(page.locator('#airport-gallery')).to_be_visible()
        assert page.url.endswith('#photos')
        assert not errors, errors
        browser.close()
    print('PASS: landing layout, offline fallback, mobile menu, legacy links, report routes and reduced motion')


if __name__ == '__main__':
    main()
