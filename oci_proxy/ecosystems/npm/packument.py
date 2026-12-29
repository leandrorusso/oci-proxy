"""Builds the "packument": the document npm reads to choose a version."""

from typing import Any

from fastapi.responses import JSONResponse

from oci_proxy.core.storage import Artifact, Listing
from oci_proxy.ecosystems.npm.names import is_dist_tag

_COPIED_FROM_LATEST = ("description", "license", "repository", "homepage")


def dist_tags(listing: Listing) -> dict[str, str]:
    """Return dist-tag -> version."""
    return {alias: tag for alias, tag in listing.aliases.items() if is_dist_tag(alias)}


def render_packument(listing: Listing, base_url: str) -> JSONResponse:
    """Describe every version of a package."""
    tags = dist_tags(listing)
    versions = {
        artifact.tag: _version(artifact, f"{base_url}/{listing.package}/-/{artifact.filename}")
        for artifact in listing.artifacts
    }
    latest = versions.get(tags.get("latest", ""), {})
    packument = {
        "_id": listing.package,
        "name": listing.package,
        "dist-tags": tags,
        "versions": versions,
        "time": _times(listing),
        **{key: latest[key] for key in _COPIED_FROM_LATEST if key in latest},
    }
    headers = {"Cache-Control": "private, no-cache", "Vary": "Authorization"}
    return JSONResponse(packument, headers=headers)


def _version(artifact: Artifact, tarball_url: str) -> dict[str, Any]:
    """Complete the stored document with the download address, which is not stored."""
    dist = artifact.metadata["dist"] | {"tarball": tarball_url}
    return artifact.metadata | {"dist": dist}


def _times(listing: Listing) -> dict[str, str]:
    times = {artifact.tag: artifact.created for artifact in listing.artifacts}
    return {"created": min(times.values()), "modified": max(times.values())} | times
