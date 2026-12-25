"""A local test web server on 127.0.0.1, the only thing fetch-page's tests ever fetch from.

Each test gives it routes, {path: Answer}; it records every request it is sent.
"""

import contextlib
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Answer:
    """promised: the Content-Length to send, where it is not the body's own (the connection then ends early)."""

    def __init__(self, status=200, body=b"", headers=None, promised=None):
        self.status = status
        self.body = body
        self.promised = len(body) if promised is None else promised
        self.headers = {"Content-Type": "text/html; charset=utf-8"}
        self.headers.update(headers or {})


def page(title="A page", text="Words of the page.", status=200, headers=None):
    body = (
        f"<!DOCTYPE html><html><head><title>{title}</title></head>"
        f"<body><article><p>{text}</p></article></body></html>"
    ).encode()
    return Answer(status, body, headers)


def redirect(to, status=302):
    return Answer(status, b"", {"Location": to, "Content-Type": "text/plain"})


class Site:
    def __init__(self):
        self.routes = {}
        self.requests = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                site.requests.append({"path": self.path, "headers": dict(self.headers)})
                answer = site.routes.get(self.path, Answer(500, b"no such route in the test"))
                self.send_response(answer.status)
                for name, value in answer.headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(answer.promised))
                self.send_header("Connection", "close")
                self.end_headers()
                with contextlib.suppress(BrokenPipeError, ConnectionResetError):
                    self.wfile.write(answer.body)  # a client past its cap stops reading

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        self.thread.start()

    def url(self, path="/"):
        return f"http://127.0.0.1:{self.server.server_address[1]}{path}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def silent_address():
    """A listening socket that never answers: (socket, address). Close the socket after."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    return sock, f"http://127.0.0.1:{sock.getsockname()[1]}/"


def closed_address():
    """An address on 127.0.0.1 where nothing listens."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return f"http://127.0.0.1:{port}/"


def raw_server(reply):
    """A server that, for each connection, reads the request, sends `reply` (bytes) and closes.

    Returns (stop, address); call stop() after.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(8)
    sock.settimeout(0.05)
    running = threading.Event()
    running.set()

    def serve():
        while running.is_set():
            try:
                conn, _ = sock.accept()
            except OSError:
                continue
            with conn:
                conn.settimeout(1)
                try:
                    conn.recv(65536)
                    conn.sendall(reply)
                except OSError:
                    pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()

    def stop():
        running.clear()
        thread.join()
        sock.close()

    return stop, f"http://127.0.0.1:{sock.getsockname()[1]}/"
