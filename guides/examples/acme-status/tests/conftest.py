import threading
from collections.abc import Iterator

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
