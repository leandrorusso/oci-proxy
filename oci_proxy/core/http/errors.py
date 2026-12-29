"""Turns errors into responses."""

import logging

from fastapi import Request
from fastapi.responses import JSONResponse

from oci_proxy.core.errors import ProxyError, RegistryError

log = logging.getLogger("oci_proxy")


async def error_response(request: Request, error: Exception) -> JSONResponse:
    """Answer with the status and the message of a ProxyError."""
    assert isinstance(error, ProxyError)
    status, message = error.status, error.message

    # Do not reveal whether a package exists to those who cannot read it.
    is_read = request.method in {"GET", "HEAD"}
    if isinstance(error, RegistryError) and is_read and status in {403, 404}:
        status, message = 404, "not found, or you have no access to it"
    if status >= 500:
        log.error("%s %s: %s", request.method, request.url.path, message)

    headers = {"WWW-Authenticate": 'Basic realm="oci-proxy"'} if status == 401 else None
    return JSONResponse({"error": message}, status, headers)
