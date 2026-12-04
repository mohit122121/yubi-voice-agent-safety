import json
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .engine import audit_json_line
from .storage import Store

log = logging.getLogger("voiceaudit.server")


def make_server(store: Store, host: str, port: int, max_body: int = 1_000_000) -> ThreadingHTTPServer:
    class H(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, {"status": "ok"})
            if self.path == "/stats":
                return self._send(200, store.stats())
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/audit":
                return self._send(404, {"error": "not found"})
            try:
                n = int(self.headers.get("Content-Length", ""))
            except ValueError:
                return self._send(411, {"error": "Content-Length required"})
            if n <= 0 or n > max_body:
                return self._send(413, {"error": f"body must be 1..{max_body} bytes"})
            res = audit_json_line(self.rfile.read(n).decode("utf-8", "replace"))
            if res["status"] != "OK":
                return self._send(422, res)
            res["storage"] = store.record_many([res])[0]
            self._send(200, res)

        def log_message(self, fmt, *args):
            log.info("%s %s", self.address_string(), fmt % args)

    return ThreadingHTTPServer((host, port), H)
