"""Run Pass Open? on this machine: the same Lambda handler, plus the web page.

Uses DynamoDB in LocalStack (AWS open source) unless AWS_ENDPOINT_URL is unset.
    uv run python scripts/local_server.py
"""

import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-south-1")

from passopen import api  # noqa: E402


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT / "frontend"), **kw)

    def _api(self, method):
        url = urlsplit(self.path)
        length = int(self.headers.get("content-length") or 0)
        event = {
            "requestContext": {"http": {"method": method}},
            "rawPath": url.path,
            "queryStringParameters": dict(parse_qsl(url.query)),
            "body": self.rfile.read(length).decode() if length else None,
        }
        res = api.handler(event, None)
        body = res["body"].encode()
        self.send_response(res["statusCode"])
        for k, v in res["headers"].items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self._api("GET")
        return super().do_GET()

    def do_POST(self):
        return self._api("POST")

    def log_message(self, fmt, *args):
        sys.stderr.write("%s\n" % (fmt % args))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8000"))
    print(f"Pass Open? on http://localhost:{port}  (model: {api.agent.model_label()})")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
