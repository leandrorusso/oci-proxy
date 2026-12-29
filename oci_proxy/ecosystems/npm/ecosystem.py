"""npm as an ecosystem: connects names, uploads, metadata and routes."""

from typing import ClassVar

from fastapi import APIRouter, Request, Response

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import NotFound
from oci_proxy.core.storage import Listing, Upload
from oci_proxy.ecosystems.npm import names
from oci_proxy.ecosystems.npm.packument import render_packument
from oci_proxy.ecosystems.npm.routes import account, dist_tags, packages
from oci_proxy.ecosystems.npm.upload import parse_publish


class Npm(Ecosystem):
    """Private scoped packages for npm, pnpm and yarn."""

    name: ClassVar[str] = "npm"
    public_url: ClassVar[str] = "https://registry.npmjs.org"

    def normalize(self, raw_name: str) -> str:
        """Check the name. npm names have a single spelling."""
        return names.check_name(raw_name)

    def repository(self, package: str) -> str:
        """@acme/ui -> npm-acme__ui"""
        return names.repository(package)

    def tag_for(self, package: str, filename: str) -> str:
        """ui-1.2.0.tgz -> 1.2.0"""
        version = names.version_in(package, filename)
        if version is None:
            raise NotFound(f"{filename} is not a file of {package}")
        return version

    def router(self) -> APIRouter:
        """Collect the routes. The package routes match almost anything, so they go last."""
        router = APIRouter(tags=["npm"])
        router.include_router(account.build(self))
        router.include_router(dist_tags.build(self))
        router.include_router(packages.build(self))
        return router

    def parse_upload(self, package: str, request: Request, body: bytes) -> Upload:
        """Validate what `npm publish` sent."""
        return parse_publish(package, body)

    def render_listing(self, listing: Listing, base_url: str, request: Request) -> Response:
        """Build the metadata document of a package."""
        return render_packument(listing, base_url)
