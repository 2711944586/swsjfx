'''Serve the release and its optional AI routing endpoint only on loopback.'''

import argparse
import json
import re
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import BoundedSemaphore

from ai_evidence import answer
from project_paths import SITE

RUNNING = BoundedSemaphore(1)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,directory=str(SITE),**kwargs)

    def do_GET(self):
        if self.path=='/api/health':
            return self.send_json(HTTPStatus.OK,{'evidence_router':True})
        path=self.path.split('?',1)[0]
        public={'/','/index.html','/research.json','/turns.json','/t100.json','/marketing.json',
                '/faa.json','/opsnet.json','/ranking-diagnostics.json'}
        if path not in public and not re.fullmatch(r'/(?:scenarios/[0-9]{4}\.js|figure-data/[FG][0-9]{2}\.js|assets/(?:figure-workbench|plotly\.min)\.js|figures/[FG][0-9]{2}\.(?:svg|csv))',path):
            return self.send_error(HTTPStatus.NOT_FOUND)
        super().do_GET()

    def send_json(self,status,payload):
        body=json.dumps(payload,ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers();self.wfile.write(body)

    def do_POST(self):
        if self.path!='/api/ask':
            return self.send_error(HTTPStatus.NOT_FOUND)
        host=self.headers.get('Host','')
        if host not in {f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}'} or self.headers.get('Origin') not in {None,f'http://{host}'}:
            return self.send_json(HTTPStatus.FORBIDDEN, {'error':'仅供同源本地使用'})
        if self.headers.get_content_type()!='application/json':
            return self.send_json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE,{'error':'需要 JSON 请求'})
        if not RUNNING.acquire(blocking=False):
            return self.send_json(HTTPStatus.TOO_MANY_REQUESTS,{'error':'上一条请求仍在处理'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=2048:
                raise ValueError('请求长度超出限制')
            self.connection.settimeout(8)
            obj=json.loads(self.rfile.read(n))
            if not isinstance(obj,dict):
                raise ValueError('预期为 JSON 对象')
            return self.send_json(HTTPStatus.OK,answer(obj.get('question')))
        except (ValueError,UnicodeError,TimeoutError):
            return self.send_json(HTTPStatus.BAD_REQUEST,{'error':'无效请求或证据版本不一致'})
        finally:
            RUNNING.release()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=8790);args=p.parse_args()
    if not (SITE/'index.html').exists():
        p.error('请先运行 python src/build_static.py 生成站点')
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print(f'http://127.0.0.1:{server.server_port}/',flush=True)
        server.serve_forever()


if __name__=='__main__':
    main()
