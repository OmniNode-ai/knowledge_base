"""A stand-in model server to try delegation against. It is not a real model.

Run it with:  python -m acme_status.local_model_service [port]
It answers every chat request with the word "Hello".
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

CHAT_REPLY = {
    "id": "stand-in",
    "object": "chat.completion",
    "created": 0,
    "model": "stand-in-model",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": "Hello"}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 5, "completion_tokens": 1, "total_tokens": 6},
}


class _ModelRequestHandler(BaseHTTPRequestHandler):
    def _reply(self, body: dict[str, object]) -> None:
        payload = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        self._reply({"object": "list", "data": [{"id": "stand-in-model", "object": "model"}]})

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._reply(CHAT_REPLY)

    def log_message(self, format: str, *args: object) -> None:
        pass


def make_server(port: int = 8766) -> HTTPServer:
    """Bind on 127.0.0.1. Port 0 picks a free port; read it from ``server_port``."""
    return HTTPServer(("127.0.0.1", port), _ModelRequestHandler)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
    try:
        server = make_server(port)
    except OSError as exc:
        raise SystemExit(f"model service: cannot listen on port {port}: {exc.strerror}") from exc
    print(f"model service listening on http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("model service stopped")
