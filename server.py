"""Servidor web local para el Dashboard de Picking y Despacho."""

from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import pathlib
import urllib.parse

import backend

PUBLIC_DIR = pathlib.Path(__file__).resolve().parent / "public"


class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def end_headers(self):
        if self.path == "/" or self.path.endswith((".html", ".js")) or ".js?" in self.path:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        super().end_headers()

    def send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/"):
            qs = urllib.parse.parse_qs(parsed.query)
            status, payload = backend.handle_api_get(parsed.path, qs)
            self.send_json(payload, status=status)
            return
        super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)
        status, payload = backend.handle_api_post(parsed.path, raw_body)
        self.send_json(payload, status=status)


if __name__ == "__main__":
    _, _, port = backend.get_config()
    server = ThreadingHTTPServer(("127.0.0.1", port), DashboardHandler)
    print(f"Dashboard disponible en http://127.0.0.1:{port}")
    server.serve_forever()
