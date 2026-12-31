#!/usr/bin/env python3
"""Run the connector on this machine, for trying it with an MCP client before it is deployed.

    python3 connector/serve.py --port 8787

Then point the client at http://127.0.0.1:8787/mcp. It answers on the loopback address only and
uses the same code as the Worker, so a result here is the result in production.
"""
import argparse
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from headcount_mcp import LIMIT, respond  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    def answer(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length > LIMIT:
            self.send_error(413)
            return
        body = self.rfile.read(length).decode("utf-8", "replace") if length else ""
        status, headers, text = respond(self.command, self.path.split("?")[0], body,
                                        self.headers.get("MCP-Protocol-Version"),
                                        getattr(self.server, "challenge", None))
        data = text.encode("utf-8")
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_GET = do_POST = do_DELETE = do_OPTIONS = do_HEAD = answer

    def log_message(self, *args):
        if not getattr(self.server, "quiet", False):
            super().log_message(*args)


def make_server(port, quiet=False, challenge=None):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.quiet = quiet
    server.challenge = challenge
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--challenge", default=os.environ.get("OPENAI_APPS_CHALLENGE"),
                        help="OpenAI domain check token to serve (default: $OPENAI_APPS_CHALLENGE)")
    args = parser.parse_args()
    server = make_server(args.port, challenge=args.challenge)
    print(f"Headcount MCP server on http://127.0.0.1:{args.port}/mcp")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    sys.exit(main())
