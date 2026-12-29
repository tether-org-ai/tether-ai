"""A model provider on this computer, for the tests: it answers like Anthropic and like an OpenAI-compatible server,
and keeps what it was sent."""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class ModelServer:
    url: str = ""
    text: str = "## Goal\n\nShip the parser."
    status: int = 200
    stop: str = ""
    """The stop reason; empty for the normal one."""
    delay_s: float = 0
    body: bytes | None = None
    """Sent as it is, instead of an answer."""
    breaks: bool = False
    """Close the connection in the middle of the answer."""
    requests: list[tuple[str, dict[str, str], dict[str, Any]]] = field(default_factory=list)

    def answer(self, path: str) -> tuple[str, bytes]:
        if self.body is not None:
            return "application/json", self.body
        if self.status != 200:
            said = json.dumps(self.requests[-1][1:])  # a careless provider, which repeats the key and the text
            return "application/json", json.dumps({"error": {"type": "x", "message": said}}).encode()
        if path.endswith("/chat/completions"):
            choice = {"message": {"role": "assistant", "content": self.text}, "finish_reason": self.stop or "stop"}
            return "application/json", json.dumps({"choices": [choice]}).encode()
        usage = {"input_tokens": 1, "output_tokens": 1}
        start = {"id": "msg_1", "type": "message", "role": "assistant", "model": "m", "content": [], "usage": usage}
        events: list[dict[str, Any]] = [
            {"type": "message_start", "message": {**start, "stop_reason": None, "stop_sequence": None}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": self.text}},
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": self.stop or "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 1},
            },
            {"type": "message_stop"},
        ]
        return "text/event-stream", "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


@contextmanager
def model_server() -> Iterator[ModelServer]:
    state = ModelServer()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            sent = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            state.requests.append((self.path, {k.lower(): v for k, v in self.headers.items()}, sent))
            time.sleep(state.delay_s)
            kind, content = state.answer(self.path)
            try:
                self.send_response(state.status)
                if 300 <= state.status < 400:
                    self.send_header("Location", f"{state.url}/elsewhere")
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content[: len(content) // 2] if state.breaks else content)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the client gave up waiting, which is what some tests are about

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
