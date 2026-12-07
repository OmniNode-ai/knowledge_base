import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from acme_status.adapters.adapter_status_source_http import AdapterStatusSourceHttp
from acme_status.local_status_service import make_server


@pytest.fixture
def http_source() -> Iterator[AdapterStatusSourceHttp]:
    server = make_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AdapterStatusSourceHttp(f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()


class _AlwaysBillingHandler(BaseHTTPRequestHandler):
    """A status service with a bug: whatever you ask about, it answers about billing."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"service": "billing", "state": "up", "detail": ""}).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def mislabeled_source() -> Iterator[AdapterStatusSourceHttp]:
    server = HTTPServer(("127.0.0.1", 0), _AlwaysBillingHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield AdapterStatusSourceHttp(f"http://127.0.0.1:{server.server_port}")
    server.shutdown()
    server.server_close()
