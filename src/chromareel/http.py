"""JSON HTTP adapter for the local acquisition and viewing stations."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from .dispatch import invoke, routes
from .wire import Conflict, Invalid, Missing, canonical, decode

MAX_BODY = 2 * 1024 * 1024


def response_status(error):
    if isinstance(error, Missing):
        return 404
    if isinstance(error, Conflict):
        return 409
    return 400


class StationServer(ThreadingHTTPServer):
    def __init__(self, address, store):
        self.store = store
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body):
        data = (canonical(body) + '\n').encode('ascii')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format_string, *args):
        return

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == '/healthz':
            self.reply(200, {'status': 'ok'})
        elif path == '/routes':
            self.reply(200, routes())
        else:
            self.reply(404, {'error': 'unknown path'})

    def do_POST(self):
        parts = urlsplit(self.path).path.split('/')
        if len(parts) != 4 or parts[:2] != ['', 'v1']:
            self.reply(404, {'error': 'use /v1/<group>/<action>'})
            return
        size = self.headers.get('Content-Length', '')
        if not size.isascii() or not size.isdigit() or len(size) > 9:
            self.reply(400, {'error': 'invalid Content-Length'})
            return
        count = int(size)
        if count > MAX_BODY:
            self.reply(413, {'error': 'request body exceeds local station limit'})
            return
        try:
            value = decode(self.rfile.read(count))
            result = invoke(self.server.store, parts[2], parts[3], value)
        except Invalid as error:
            self.reply(response_status(error), {'error': str(error)})
        except OSError:
            self.reply(500, {'error': 'spool unavailable'})
        else:
            self.reply(200, result)
