"""Independent verifier: minimal stand-in for the PUMA Python pipeline.

Only exists so the backend under test has an upstream that answers.
Run: python3 evidence/independent-verifier/stub_pipeline.py 8099
"""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
LOG = []
LOCK = threading.Lock()


def answer_payload():
    return {
        "answer": "stub answer",
        "abstained": False,
        "limitations": [],
        "evidence": [],
        "stages": [],
        "metrics": {},
        "strategy": "staged_agent",
        "model": "stub-model",
    }


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _send(self, code, obj, raw=None, ctype="application/json"):
        body = raw if raw is not None else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self, method):
        with LOCK:
            LOG.append(method + " " + self.path)

    def do_GET(self):
        self._record("GET")
        path = self.path.split("?", 1)[0]
        if path == "/v1/health":
            self._send(200, {"status": "ok", "provider_configured": True, "model": "stub-model",
                             "strategies": ["direct_vqa", "rag_vqa", "staged_agent", "tool_vqa"]})
        elif path == "/v1/datasets":
            self._send(200, {"datasets": [], "total": 0})
        elif path == "/v1/datasets/records":
            self._send(200, {"records": [], "total": 0, "limit": 20, "offset": 0})
        elif path == "/v1/datasets/image":
            self._send(404, {"detail": "no image"})
        elif path == "/v1/experiments":
            self._send(200, [])
        else:
            self._send(404, {"detail": "unknown " + path})

    def do_POST(self):
        self._record("POST")
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        path = self.path.split("?", 1)[0]
        if path == "/v1/answer":
            self._send(200, answer_payload())
        elif path == "/v1/experiments":
            self._send(202, {"id": "stub-run", "status": "queued"})
        elif path.endswith("/select"):
            self._send(200, {"id": "stub-run", "status": "selected"})
        else:
            self._send(404, {"detail": "unknown " + path})

    def do_DELETE(self):
        self._record("DELETE")
        self._send(404, {"detail": "unknown"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.serve_forever()
