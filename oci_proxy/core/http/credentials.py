"""Reads the credentials of a request, as a FastAPI dependency."""

import base64
from typing import Annotated

from fastapi import Depends, Request

from oci_proxy.core.errors import Unauthorized
from oci_proxy.core.registry import Credentials


def read_credentials(request: Request) -> Credentials | None:
    """Accept Basic, and Bearer with the same content: base64 of user:password."""
    header = request.headers.get("authorization")
    if not header:
        return None
    scheme, _, value = header.partition(" ")
    try:
        decoded = base64.b64decode(value.strip(), validate=True).decode()
    except ValueError:
        decoded = ""
    username, _, password = decoded.partition(":")
    if scheme.lower() not in {"basic", "bearer"} or not username or not password:
        raise Unauthorized("invalid credentials: expected base64 of user:password")
    return Credentials(username, password)


User = Annotated[Credentials | None, Depends(read_credentials)]
