"""Entrypoint Serverless de Vercel para /api/*."""

from http.server import BaseHTTPRequestHandler
import json
import pathlib
import sys
import urllib.parse

ROOT_DIR = str(pathlib.Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import backend  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def send_json(self, payload: dict, status: int = 200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        status, payload = backend.handle_api_get(parsed.path, qs)
        self.send_json(payload, status=status)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length)
        status, payload = backend.handle_api_post(parsed.path, raw_body)
        self.send_json(payload, status=status)
