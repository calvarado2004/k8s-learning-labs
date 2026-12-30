#!/usr/bin/env python3
"""Minimal ImagePolicyWebhook backend for the CKS lab."""
import argparse
import json
import ssl
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("webhook: " + (fmt % args), flush=True)

    def do_GET(self):
        body = b"ks-image-policy-webhook-ready\n"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            review = json.loads(self.rfile.read(length) or b"{}")
            images = [c.get("image", "") for c in review.get("spec", {}).get("containers", [])]
            denied = any("danger-danger" in image for image in images)
            status = {"allowed": not denied}
            if denied:
                status["reason"] = "Images containing danger-danger are not allowed"
            response = {
                "apiVersion": "imagepolicy.k8s.io/v1alpha1",
                "kind": "ImageReview",
                "status": status,
            }
            print("POST image check: " + ", ".join(images) + (" -> FORBIDDEN" if denied else " -> allowed"), flush=True)
            data = json.dumps(response).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as exc:
            print("webhook error: %s" % exc, flush=True)
            self.send_response(500)
            self.end_headers()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--port", type=int, default=9443)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(args.cert, args.key)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    print("CKS ImagePolicyWebhook listening on :%d" % args.port, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
