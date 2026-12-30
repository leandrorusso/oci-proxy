"""Install and publish.

npm sends "@acme/ui" as "@acme%2fui", which is decoded before routing: a package is therefore
a path of one or two segments.
"""

from fastapi import APIRouter, Request, Response

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import NotFound, NotSupported
from oci_proxy.core.http.credentials import User


def build(npm: Ecosystem) -> APIRouter:
    """Return the package routes. The order matters: the last ones match almost anything."""
    router = APIRouter()

    @router.put("/{package:path}/-rev/{revision}")
    @router.delete("/{package:path}/-rev/{revision}")
    async def unpublish() -> Response:
        raise NotSupported("npm unpublish is not supported: delete the tag in the registry")

    @router.get("/{package:path}/-/{filename}")
    @router.head("/{package:path}/-/{filename}")
    async def download(package: str, filename: str, request: Request, user: User) -> Response:
        return await npm.serve_file(package, filename, request, user)

    @router.get("/@{scope}/{name}/{version}")
    async def scoped_version(scope: str, name: str, version: str, request: Request) -> Response:
        return _public_version(f"@{scope}/{name}", request)

    @router.get("/{package:path}")
    @router.head("/{package:path}")
    async def metadata(package: str, request: Request, user: User) -> Response:
        name, _, version = package.partition("/")
        if version and not name.startswith("@"):
            return _public_version(name, request)
        return await npm.serve_listing(package, request, user)

    @router.put("/{package:path}")
    async def publish(package: str, request: Request, user: User) -> Response:
        return await npm.receive_upload(request, user, package)

    def _public_version(package: str, request: Request) -> Response:
        """Single versions are requested by tools such as corepack, for public packages."""
        if npm.locate(package) is None:
            return npm.redirect_to_public(request)
        raise NotFound("single versions are not served here: request the whole package")

    return router
