from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import mimetypes
from urllib.parse import urlsplit
from polyanvil.algebra.errors import InputError
from .jsonio import decode
from .routes import GET, POST

STATIC = Path(__file__).parent / 'static'
ASSETS = {'/':'index.html','/style.css':'style.css','/app.js':'app.js','/render.js':'render.js','/client.js':'client.js'}

class Handler(BaseHTTPRequestHandler):
    def respond(self, code, data, kind='application/json; charset=utf-8'):
        if isinstance(data, dict):
            data = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in GET:
            self.respond(200,GET[path]())
        elif path in ASSETS:
            file = STATIC / ASSETS[path]
            self.respond(200,file.read_bytes(), (mimetypes.guess_type(file)[0] or 'application/octet-stream')+'; charset=utf-8')
        else:
            self.respond(404,{'error':'未知接口'})

    def do_POST(self):
        path = urlsplit(self.path).path
        if path not in POST:
            self.respond(404,{'error':'未知接口'})
            return
        try:
            length = int(self.headers.get('Content-Length','0'))
            if not 0 < length <= 2_000_000:
                raise InputError('请求体须在 2 MB 以内且非空')
            self.respond(200,POST[path](decode(self.rfile.read(length))))
        except (InputError, ValueError) as exc:
            self.respond(422,{'error':str(exc)})

    def log_message(self, *_):
        pass


def create_server(port=8786):
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)
