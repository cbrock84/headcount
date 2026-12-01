"""Cloudflare Worker entry point. Everything but the request plumbing is in headcount_mcp.py."""
from urllib.parse import urlparse

from workers import Response, WorkerEntrypoint

from headcount_mcp import respond


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        body = await request.text() if request.method == "POST" else ""
        status, headers, text = respond(request.method, urlparse(request.url).path, body)
        return Response(text if text else None, status=status, headers=headers)
