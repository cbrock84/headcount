"""Cloudflare Worker entry point. Everything but the request plumbing is in headcount_mcp.py."""
from urllib.parse import urlparse

from workers import Response, WorkerEntrypoint

from headcount_mcp import LIMIT, respond


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        if int(request.headers.get("Content-Length") or 0) > LIMIT:
            return Response(None, status=413)
        body = await request.text() if request.method == "POST" else ""
        status, headers, text = respond(request.method, urlparse(request.url).path, body,
                                        request.headers.get("MCP-Protocol-Version"))
        return Response(text if text else None, status=status, headers=headers)
