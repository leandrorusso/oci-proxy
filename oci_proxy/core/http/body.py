"""Reads request bodies within a limit."""

from fastapi import Request

from oci_proxy.core.errors import TooLarge


async def read_body(request: Request, limit: int) -> bytes:
    """Return the body, or raise TooLarge as soon as it exceeds the limit."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise TooLarge(f"the request is larger than {limit} bytes")
    return bytes(body)
