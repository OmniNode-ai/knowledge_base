"""A tiny local status service to try acme-status against. It is not a real service.

Run it with:  python -m acme_status.local_status_service [port]
It answers GET /status/<service> for the two services below and 404 for any other.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

STATUSES = {
    "billing": {"service": "billing", "state": "up", "detail": ""},
    "checkout": {"service": "checkout", "state": "down", "detail": "database unreachable"},
}


class _StatusRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        body = STATUSES.get(self.path.removeprefix("/status/"))
        self.send_response(200 if body else 404)
        self.end_headers()
        self.wfile.write(json.dumps(body or {}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


def make_server(port: int = 8765) -> HTTPServer:
    """Bind on 127.0.0.1. Port 0 picks a free port; read it from ``server_port``."""
    return HTTPServer(("127.0.0.1", port), _StatusRequestHandler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    try:
        server = make_server(port)
    except OSError as exc:
        raise SystemExit(f"status service: cannot listen on port {port}: {exc.strerror}") from exc
    print(f"status service listening on http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("status service stopped")
