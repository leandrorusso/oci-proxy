"""The interface every ecosystem implements, and the request flow they share."""

import asyncio
from abc import ABC, abstractmethod
from typing import ClassVar
from urllib.parse import quote

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from oci_proxy.core.config import Settings
from oci_proxy.core.errors import Forbidden, InvalidUpload, NotFound
from oci_proxy.core.http.body import read_body
from oci_proxy.core.registry import Credentials
from oci_proxy.core.storage import ArtifactStore, Listing, Location, Upload


class Ecosystem(ABC):
    """Translates one package manager's protocol to and from OCI artifacts."""

    name: ClassVar[str]  # "npm": used in URLs, settings and media types
    public_url: ClassVar[str]  # Where public packages are redirected

    def __init__(self, store: ArtifactStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    # --- Names ---------------------------------------------------------

    @abstractmethod
    def normalize(self, raw_name: str) -> str:
        """Return the canonical package name, or raise InvalidName.

        Must accept every public name, even those that `repository` cannot represent.
        """

    @abstractmethod
    def repository(self, package: str) -> str:
        """Return the OCI repository name, or raise InvalidName if it cannot be represented.

        Two packages must never share one.
        """

    @abstractmethod
    def tag_for(self, package: str, filename: str) -> str:
        """Return the OCI tag that holds this file, or raise NotFound."""

    # --- Protocol ------------------------------------------------------

    @abstractmethod
    def router(self) -> APIRouter:
        """Return the URLs this package manager calls."""

    @abstractmethod
    def parse_upload(self, request: Request, body: bytes) -> Upload:
        """Validate a publish request, or raise InvalidUpload.

        Runs in a thread, because hashing and unpacking are slow.
        """

    @abstractmethod
    def render_listing(self, listing: Listing, base_url: str, request: Request) -> Response:
        """Build the index page that clients read to choose a version."""

    # --- Shared request flow -------------------------------------------

    async def serve_listing(
        self, raw_name: str, request: Request, user: Credentials | None
    ) -> Response:
        """Answer with the index of a package."""
        location = self.locate(raw_name)
        if location is None:
            return self.redirect_to_public(request)
        listing = await self.store.listing(location, user)
        if not listing.artifacts:
            raise NotFound("not found, or you have no access to it")
        return self.render_listing(listing, self._base_url(request), request)

    async def serve_file(
        self, raw_name: str, filename: str, request: Request, user: Credentials | None
    ) -> Response:
        """Stream one file."""
        location = self.locate(raw_name)
        if location is None:
            return self.redirect_to_public(request)
        tag = self.tag_for(location.package, filename)
        artifact = await self.store.find(location, tag, user)
        if artifact is None:
            raise NotFound("not found, or you have no access to it")

        # Opened for HEAD too: this is where the registry checks the user.
        download = await self.store.open(location, artifact, user)
        headers = {
            "Content-Length": str(artifact.size),
            "Cache-Control": "private, max-age=31536000, immutable",
        }
        media_type = "application/octet-stream"
        if request.method == "HEAD":
            await download.close()
            return Response(headers=headers, media_type=media_type)
        return StreamingResponse(download.chunks(), headers=headers, media_type=media_type)

    async def receive_upload(
        self, request: Request, user: Credentials | None, raw_name: str | None = None
    ) -> Response:
        """Publish one file. Pass the name if the URL contains it, to refuse early."""
        expected = self.locate_private(raw_name) if raw_name is not None else None
        # Before reading a body that may be large.
        await self.store.check_credentials(user)
        body = await read_body(request, self.settings.max_body)
        upload = await asyncio.to_thread(self.parse_upload, request, body)
        location = self.locate_private(upload.package)
        if expected and location != expected:
            raise InvalidUpload("the package name does not match the URL")
        await self.store.publish(location, upload, user)
        return JSONResponse({"ok": True}, 201)

    # --- Private and public names --------------------------------------

    def locate(self, raw_name: str) -> Location | None:
        """Return where a private package is stored, or None if the package is public."""
        package = self.normalize(raw_name)
        if not self.settings.is_private(self.name, package):
            return None
        return Location(self.name, package, self.repository(package))

    def locate_private(self, raw_name: str) -> Location:
        """Like `locate`, for operations that make no sense on public packages."""
        location = self.locate(raw_name)
        if location is None:
            raise Forbidden(f"{raw_name} is not private: add it to {self.name.upper()}_PRIVATE")
        return location

    def redirect_to_public(self, request: Request) -> Response:
        """Send the client to the same path on the public registry."""
        if not self.settings.public_redirect:
            raise NotFound("public packages are not served here")
        # Only the path: the query and the credentials stay here.
        path = request.scope["path"].removeprefix(f"/{self.name}")
        return RedirectResponse(self.public_url + quote(path, safe="/@"), 302)

    def _base_url(self, request: Request) -> str:
        """Return the address of this ecosystem, as seen by the client."""
        root = self.settings.public_url or str(request.base_url).rstrip("/")
        return f"{root}/{self.name}"
