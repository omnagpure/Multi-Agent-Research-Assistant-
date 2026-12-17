"""Shared HTTP settings for every outgoing request (Groq, Tavily, web pages).

Why force IPv4: on networks where IPv6 is advertised but doesn't actually work,
every new connection first waits ~21 s for IPv6 to time out (Windows' default)
before falling back to IPv4. Binding to 0.0.0.0 makes httpx use IPv4 straight away.
Set FORCE_IPV4=false in .env to turn this off.
"""

from types import ModuleType

import httpx

from app.config import settings


def transport(lib: ModuleType = httpx):
    """An IPv4-only transport, or None to let the HTTP library use its default.

    `lib` is httpx for our own requests. The openai SDK uses its own fork, httpx2,
    which has the same API but needs its own transport class.
    """
    if settings.force_ipv4:
        return lib.HTTPTransport(local_address="0.0.0.0")
    return None
