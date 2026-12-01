"""A small local web server for the page, so it can reload itself when the graph is rebuilt."""

from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class LiveServer:
    """LiveServer(folder, port).start() serves `folder` on http://127.0.0.1:port/ in a background thread."""

    def __init__(self, folder: str | Path, port: int = 8765) -> None:
        self.folder = Path(folder).resolve()
        self.port = port
        self._server: ThreadingHTTPServer | None = None

    @property
    def port(self) -> int:
        return self._port

    @port.setter
    def port(self, value: int) -> None:
        if not 0 <= value <= 65535:
            raise ValueError("port must be between 0 and 65535")
        self._port = value

    def url(self, file: str | Path) -> str:
        return f"http://127.0.0.1:{self.port}/{Path(file).resolve().relative_to(self.folder).as_posix()}"

    def start(self) -> LiveServer:
        handler = functools.partial(_QuietHandler, directory=str(self.folder))
        self._server = ThreadingHTTPServer(("127.0.0.1", self.port), handler)  # local only, never the network
        self.port = self._server.server_address[1]  # the real port when 0 was asked for
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def stop(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
