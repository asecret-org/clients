"""Receive one owner-approved return on a caller-controlled loopback interface."""

from __future__ import annotations

import math
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from ._wire import ProtocolError, require, url_parts


class _IPv6Server(ThreadingHTTPServer):
    address_family = socket.AF_INET6


def pair_local(asecret_server, *, present, name, client_id, redirect_uri, persistent, timeout):
    require(callable(present), "Supply a function that presents the pairing URL to the owner")
    require(type(timeout) in (int, float) and math.isfinite(timeout) and timeout > 0,
            "Choose a positive pairing timeout")
    require((name is None) != (client_id is None) and isinstance(name or client_id, str)
            and (name or client_id).strip(), "Choose a public agent name or a registered client ID")
    require(not client_id or redirect_uri, "Supply the exact registered loopback callback")
    host, port, path = "127.0.0.1", 0, "/callback"
    if redirect_uri is not None:
        address = url_parts(redirect_uri, loopback=True)
        require(address.scheme == "http" and address.hostname in {"127.0.0.1", "::1"}
                and address.port is not None and "?" not in redirect_uri and address.path.startswith("/"),
                "Use the registered HTTP loopback URL with an explicit port and path")
        host, port, path = address.hostname, address.port, address.path

    received = threading.Event()
    lock = threading.Lock()
    returned = None

    class Handler(BaseHTTPRequestHandler):
        timeout = 3

        def log_message(self, *args):
            # A callback query contains an authorization code. It must not enter an access log.
            pass

        def respond(self, status, message):
            data = message.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            nonlocal returned
            if (self.headers.get_all("Host") != [authority] or len(self.path) > 8192
                    or self.path.partition("?")[0] != path):
                self.respond(404, "This is not the return address for the current connection.")
                return
            target = "http://" + authority + self.path
            try:
                flow._return_parameters(target)
            except (ProtocolError, ValueError):
                self.respond(400, "This return does not match the current connection.")
                return
            with lock:
                accepted = returned is None and time.monotonic() < deadline
                if accepted:
                    returned = target
                    received.set()
            if accepted:
                self.respond(200, "aSecret received your decision. Return to your agent.")
            else:
                self.respond(409, "This connection is no longer accepting a decision.")

    server_type = _IPv6Server if host == "::1" else ThreadingHTTPServer
    try:
        server = server_type((host, port), Handler)
    except OSError:
        raise ProtocolError("The registered loopback address is unavailable on this computer") from None
    with server:
        authority = ("[::1]" if host == "::1" else host) + ":" + str(server.server_port)
        callback = redirect_uri or ("http://" + authority + path)
        require(urlsplit(callback).netloc == authority, "Use the exact bound loopback address")
        if client_id is None:
            client_id = asecret_server.register_client(name, callback, persistent=persistent)
        flow = asecret_server.begin_connection(client_id, callback, persistent=persistent)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        deadline = time.monotonic() + min(timeout, 300)
        thread.start()
        try:
            present(flow.authorization_url)
            if not received.wait(max(0, deadline - time.monotonic())):
                raise ProtocolError("Pairing timed out. Start a new connection when the owner is ready")
        finally:
            server.shutdown()
            thread.join()
    return flow.finish(returned)
