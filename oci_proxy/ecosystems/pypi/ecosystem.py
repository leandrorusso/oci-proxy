"""Python as an ecosystem: connects names, uploads, indexes and routes."""

import re
from typing import ClassVar

from fastapi import APIRouter, Request, Response

from oci_proxy.core.config import ConfigError, Settings
from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import InvalidName, NotFound
from oci_proxy.core.storage import ArtifactStore, Listing, Upload, file_tag, repository_name
from oci_proxy.ecosystems.pypi import routes
from oci_proxy.ecosystems.pypi.simple_index import render_index
from oci_proxy.ecosystems.pypi.standards import normalize_name, parse_filename
from oci_proxy.ecosystems.pypi.upload import parse_publish


class Pypi(Ecosystem):
    """Private packages for pip, uv, twine and poetry."""

    name: ClassVar[str] = "pypi"
    public_url: ClassVar[str] = "https://pypi.org"

    def __init__(self, store: ArtifactStore, settings: Settings) -> None:
        super().__init__(store, settings)
        # "acme_*" would match no normalized name, and send private names to PyPI.
        for pattern in settings.private.get(self.name, ()):
            if re.search(r"[_.]|--", pattern):
                raise ConfigError(f"PYPI_PRIVATE: write {pattern!r} with single hyphens only")

    def normalize(self, raw_name: str) -> str:
        """Acme.Utils -> acme-utils"""
        try:
            return normalize_name(raw_name)
        except ValueError as error:
            raise InvalidName(f"{raw_name!r} is not a valid Python package name") from error

    def repository(self, package: str) -> str:
        """acme-utils -> pypi_acme-utils"""
        return repository_name(self.name, package, package)

    def tag_for(self, package: str, filename: str) -> str:
        """acme_utils-1.2.0.tar.gz -> 1.2.0-<hash>"""
        try:
            release = parse_filename(filename)
        except ValueError as error:
            raise NotFound(f"{filename!r} is not a Python package file") from error
        if release.package != package:
            raise NotFound(f"{filename} is not a file of {package}")
        return file_tag(release.version, filename)

    def router(self) -> APIRouter:
        """Return the URLs this package manager calls."""
        return routes.build(self)

    def parse_upload(self, request: Request, body: bytes) -> Upload:
        """Validate what twine, uv or poetry sent."""
        upload = parse_publish(request.headers.get("content-type", ""), body)
        # The name in the form decides where the file goes: it must be the one of the file.
        self.tag_for(self.normalize(upload.package), upload.filename)
        return upload

    def render_listing(self, listing: Listing, base_url: str, request: Request) -> Response:
        """Build the list of files."""
        return render_index(listing, base_url, request)
