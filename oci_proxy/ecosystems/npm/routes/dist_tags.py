"""npm dist-tag: ls, add and rm."""

import json

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import InvalidUpload, NotFound
from oci_proxy.core.http.body import read_body
from oci_proxy.core.http.credentials import User
from oci_proxy.ecosystems.npm.names import is_dist_tag, is_version
from oci_proxy.ecosystems.npm.packument import dist_tags

_MAX_BODY = 1024


def build(npm: Ecosystem) -> APIRouter:
    """Return the dist-tag routes."""
    router = APIRouter(prefix="/-/package/{package:path}/dist-tags")

    @router.get("")
    async def list_tags(package: str, request: Request, user: User) -> Response:
        location = npm.locate(package)
        if location is None:
            return npm.redirect_to_public(request)
        return JSONResponse(dist_tags(await npm.store.listing(location, user)))

    @router.put("/{tag}", status_code=201)
    async def set_tag(package: str, tag: str, request: Request, user: User) -> dict[str, bool]:
        location = npm.locate_private(package)
        _check_tag(tag)
        await npm.store.check_credentials(user)
        version = _read_version(await read_body(request, _MAX_BODY))
        if await npm.store.find(location, version, user) is None:
            raise NotFound(f"{package}@{version} does not exist")
        await npm.store.set_alias(location, tag, version, user)
        return {"ok": True}

    @router.delete("/{tag}")
    async def remove_tag(package: str, tag: str, user: User) -> dict[str, bool]:
        location = npm.locate_private(package)
        _check_tag(tag)
        if tag == "latest":
            raise InvalidUpload("the dist-tag 'latest' cannot be removed")
        await npm.store.remove_alias(location, tag, user)
        return {"ok": True}

    return router


def _check_tag(tag: str) -> None:
    """Refuse versions in particular: they must never be moved or deleted."""
    if not is_dist_tag(tag):
        raise InvalidUpload(f"{tag!r} is not a valid dist-tag")


def _read_version(body: bytes) -> str:
    try:
        version = json.loads(body)
    except (ValueError, RecursionError):
        version = None
    if not isinstance(version, str) or not is_version(version):
        raise InvalidUpload("the body must be a version, as a JSON string")
    return version
