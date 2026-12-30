#!/usr/bin/env python3
"""Two tiny HTTP endpoints used by the CKS metadata-server policy question."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(port, body):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def do_GET(self):
            data = (body + "\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    # A small subclass is needed because each port has a distinct body.
    handler = type("Handler%d" % port, (Handler,), {})
    server = ThreadingHTTPServer(("192.168.100.21", port), handler)
    server.serve_forever()


if __name__ == "__main__":
    threading.Thread(target=serve, args=(9055, "metadata server"), daemon=True).start()
    serve(9099, "other server")
