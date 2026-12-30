"""The requests of Maven and Gradle: reading and writing paths."""

import hashlib

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import InvalidUpload, NotFound
from oci_proxy.core.http.body import read_body
from oci_proxy.core.http.credentials import User
from oci_proxy.core.registry import Credentials
from oci_proxy.core.storage import Location
from oci_proxy.ecosystems.maven.layout import Target, parse_path, possible_packages

_MAX_CHECKSUM = 1024


def build(maven: Ecosystem) -> APIRouter:
    """Return the routes."""
    router = APIRouter(tags=["maven"])

    @router.get("/{path:path}")
    @router.head("/{path:path}")
    async def read(path: str, request: Request, user: User) -> Response:
        target = parse_path(path)
        location = maven.locate(target.package) if target.package else None
        if location is None:
            _check_public(target)
            return maven.redirect_to_public(request)
        if target.version is None:
            index = await maven.serve_listing(location.package, request, user)
            if target.checksum:
                return PlainTextResponse(hashlib.new(target.checksum, index.body).hexdigest())
            return index
        if target.checksum:
            return PlainTextResponse(await _stored_checksum(location, target, user))
        file = f"{target.version}/{target.filename}"
        return await maven.serve_file(location.package, file, request, user)

    @router.put("/{path:path}")
    async def write(path: str, request: Request, user: User) -> Response:
        target = parse_path(path)
        if target.package is None:
            raise InvalidUpload(f"{path!r} does not follow the Maven repository layout")
        if target.version is None:
            # We build the metadata from the stored files: accept the client's, and drop it.
            await maven.store.check_credentials(user)
            await read_body(request, maven.settings.max_body)
            return JSONResponse({"ok": True}, 201)
        if target.checksum:
            location = maven.locate_private(target.package)
            sent = (await read_body(request, _MAX_CHECKSUM)).decode(errors="replace").split()
            if sent[:1] != [await _stored_checksum(location, target, user)]:
                raise InvalidUpload(f"{target.filename} does not match its {target.checksum}")
            return JSONResponse({"ok": True}, 201)
        return await maven.receive_upload(request, user, target.package)

    def _check_public(target: Target) -> None:
        """Do not reveal private names to the public registry through unusual paths.

        Such as the metadata of a whole group, or of a SNAPSHOT version.
        """
        if target.version is None and any(
            maven.settings.is_private(maven.name, package)
            for package in possible_packages(target.segments)
        ):
            raise NotFound("not found")

    async def _stored_checksum(location: Location, target: Target, user: Credentials | None) -> str:
        tag = maven.tag_for(location.package, f"{target.version}/{target.filename}")
        artifact = await maven.store.find_allowed(location, tag, user)
        if artifact is None:
            raise NotFound("not found, or you have no access to it")
        checksum: str = artifact.metadata[str(target.checksum)]
        return checksum

    return router
