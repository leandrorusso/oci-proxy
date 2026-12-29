"""npm login, whoami and ping."""

import json

from fastapi import APIRouter, Request

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import InvalidUpload, Unauthorized
from oci_proxy.core.http.body import read_body
from oci_proxy.core.http.credentials import User
from oci_proxy.core.registry import Credentials

_MAX_BODY = 64 * 1024


def build(npm: Ecosystem) -> APIRouter:
    """Return the account routes."""
    router = APIRouter()

    @router.get("/-/ping")
    async def ping() -> dict[str, str]:
        return {}

    @router.get("/-/whoami")
    async def whoami(user: User) -> dict[str, str]:
        if user is None:
            raise Unauthorized("not logged in")
        await npm.store.check_credentials(user)
        return {"username": user.username}

    @router.put("/-/user/org.couchdb.user:{username}", status_code=201)
    async def login(username: str, request: Request) -> dict[str, str | bool]:
        user = _read_login(username, await read_body(request, _MAX_BODY))
        await npm.store.check_credentials(user)
        # There are no sessions: the token is the credentials themselves.
        return {"ok": True, "id": f"org.couchdb.user:{username}", "token": user.encoded}

    return router


def _read_login(username: str, body: bytes) -> Credentials:
    try:
        document = json.loads(body)
        name, password = document["name"], document["password"]
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise InvalidUpload("user name and password are required") from error
    if name != username or ":" in username or not isinstance(password, str) or not password:
        raise InvalidUpload("user name and password are required")
    return Credentials(username, password)
