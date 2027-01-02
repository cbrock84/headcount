"""Cloudflare Worker entry point. Everything but the request plumbing is in headcount_mcp.py."""
from urllib.parse import urlparse

from workers import Response, WorkerEntrypoint

from headcount_mcp import LIMIT, respond

# The name of the Worker variable that holds OpenAI's domain check token. See connector/DEPLOY.md.
CHALLENGE = "OPENAI_APPS_CHALLENGE"


def header(request, name):
    """A request header as text, or None when the request has none.

    `request.headers.get` is JavaScript's, which answers a missing header with `null`. Pyodide
    hands that over as `JsNull`, not None, so a plain `is None` test would take it for a value.
    """
    value = request.headers.get(name)
    return value if isinstance(value, str) else None


def setting(env, name):
    """A Worker variable as text, or None when it is not set (JavaScript's `undefined`)."""
    value = getattr(env, name, None)
    return value if isinstance(value, str) and value.strip() else None


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        size = header(request, "Content-Length")
        if size is not None and size.strip().isdigit() and int(size) > LIMIT:
            return Response(None, status=413)
        body = await request.text() if request.method == "POST" else ""
        status, headers, text = respond(request.method, urlparse(request.url).path, body,
                                        header(request, "MCP-Protocol-Version"),
                                        setting(getattr(self, "env", None), CHALLENGE))
        return Response(text if text else None, status=status, headers=headers)
