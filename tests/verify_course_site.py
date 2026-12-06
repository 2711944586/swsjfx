"""Check gallery downloads, responsive layout and old workbench deep links."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from src.course_reports import WORK


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *_): pass

    def handle(self):
        try: super().handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError): pass


def verify(base, out):
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        for width,height in [(1440,1000),(390,844)]:
            page=browser.new_page(viewport=dict(width=width,height=height));errors=[]
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto(base+'course-reports.html',wait_until='domcontentloaded');page.locator('figure').first.wait_for()
            assert page.locator('.report').count()==4 and page.locator('figure').count()==86
            assert page.locator('img[src$=".svg"]').count()==86
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert page.locator('.actions').locator('a').count()==8
            page.get_by_role('navigation',name='实验报告目录').get_by_text('数据采集').click()
            assert page.url.endswith('#report-01')
            hero=page.locator('[id="01-01"] img'); hero.evaluate('e => e.scrollIntoView()');page.wait_for_function("document.querySelector('[id=\"01-01\"] img').naturalWidth>0")
            # The gallery is reachable through existing workbench bookmarks and links.
            page.goto(base+'workbench.html#report=3&chart=E03');page.wait_for_url('**/course-reports.html#03-19')
            page.wait_for_function("document.querySelector('[id=\"03-19\"] img').naturalWidth>0")
            if out:
                page.goto(base+'course-reports.html#report-01');page.locator('.cover').first.wait_for()
                page.screenshot(path=str(out/f'course-{width}.png'))
            assert not errors, errors
            page.close()
        browser.close()


def main():
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--url');p.add_argument('--site',type=Path,default=WORK/'site');a=p.parse_args()
    if a.url: verify(a.url.rstrip('/')+'/',None)
    else:
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(Quiet,directory=str(a.site)));thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try: verify(f'http://127.0.0.1:{server.server_port}/',a.site)
        finally:server.shutdown();server.server_close();thread.join()
    print('Course gallery passed: 86 SVGs, 8 downloads, desktop/mobile layout and legacy chart route')


if __name__=='__main__': main()
