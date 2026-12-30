"""Maven as an ecosystem: connects paths, uploads, metadata and routes."""

import hashlib
from typing import ClassVar

from fastapi import APIRouter, Request, Response

from oci_proxy.core.config import ConfigError, Settings
from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.core.errors import InvalidUpload, NotSupported
from oci_proxy.core.storage import ArtifactStore, Listing, Upload, file_tag
from oci_proxy.ecosystems.maven import layout, routes
from oci_proxy.ecosystems.maven.metadata import render_metadata
from oci_proxy.ecosystems.maven.pom import check_pom


class Maven(Ecosystem):
    """Private packages for Maven and Gradle. A package is "group:artifact"."""

    name: ClassVar[str] = "maven"
    public_url: ClassVar[str] = "https://repo.maven.apache.org/maven2"

    def __init__(self, store: ArtifactStore, settings: Settings) -> None:
        super().__init__(store, settings)
        # "com.acme.*" would not match com.acme:core, and send it to Maven Central.
        for pattern in settings.private.get(self.name, ()):
            if pattern.count(":") != 1:
                raise ConfigError(f"MAVEN_PRIVATE: write {pattern!r} as group:artifact")

    def normalize(self, raw_name: str) -> str:
        """Check the name. Maven names have a single spelling."""
        return layout.check_package(raw_name)

    def repository(self, package: str) -> str:
        """com.acme:core -> maven_com-acme_core_<hash>"""
        return layout.repository(package)

    def tag_for(self, package: str, filename: str) -> str:
        """1.0/core-1.0.jar -> 1.0-<hash>. The file name alone does not tell the version."""
        version, _, name = filename.partition("/")
        return file_tag(version, name)

    def router(self) -> APIRouter:
        """Return the URLs this package manager calls."""
        return routes.build(self)

    def parse_upload(self, request: Request, body: bytes) -> Upload:
        """Validate one file of a version."""
        target = layout.parse_path(request.path_params["path"])
        if target.package is None or target.version is None:
            raise InvalidUpload("the path is not the one of a file")
        if layout.is_snapshot(target.version):
            raise NotSupported("SNAPSHOT versions are not supported: publish a release version")
        if not body:
            raise InvalidUpload("the file is empty")
        group, artifact = target.package.split(":")
        if target.filename == f"{artifact}-{target.version}.pom":
            check_pom(body, group, artifact, target.version)
        checksums = {name: hashlib.new(name, body).hexdigest() for name in layout.CHECKSUMS}
        return Upload(
            package=target.package,
            version=target.version,
            tag=file_tag(target.version, target.filename),
            filename=target.filename,
            content=body,
            metadata={"version": target.version} | checksums,
        )

    def render_listing(self, listing: Listing, base_url: str, request: Request) -> Response:
        """Build maven-metadata.xml."""
        headers = {"Cache-Control": "private, no-cache", "Vary": "Authorization"}
        return Response(render_metadata(listing), headers=headers, media_type="text/xml")
