"""The URLs that Python clients call."""

from fastapi import APIRouter, Request, Response

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import NotFound
from oci_proxy.core.http.credentials import User
from oci_proxy.ecosystems.pypi.simple_index import core_metadata


def build(pypi: Ecosystem) -> APIRouter:
    """Return the routes. The metadata route goes before the one of the files."""
    router = APIRouter(tags=["pypi"])

    @router.get("/simple/{package}/")
    async def index(package: str, request: Request, user: User) -> Response:
        return await pypi.serve_listing(package, request, user)

    @router.get("/files/{package}/{filename}.metadata")
    async def metadata(package: str, filename: str, user: User) -> Response:
        # Unlike `find`, `listing` always asks the registry whether this user may read.
        listing = await pypi.store.listing(pypi.locate_private(package), user)
        for artifact in listing.artifacts:
            if artifact.filename == filename and (content := core_metadata(artifact)):
                return Response(content, media_type="application/octet-stream")
        raise NotFound("not found, or you have no access to it")

    @router.get("/files/{package}/{filename}")
    @router.head("/files/{package}/{filename}")
    async def download(package: str, filename: str, request: Request, user: User) -> Response:
        return await pypi.serve_file(package, filename, request, user)

    @router.post("/legacy/")
    async def upload(request: Request, user: User) -> Response:
        return await pypi.receive_upload(request, user)

    return router
