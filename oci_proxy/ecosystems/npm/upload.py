"""Validates the document sent by `npm publish`."""

import base64
import hashlib
import json
from typing import Any

from oci_proxy.core.archive import read_from_tarball
from oci_proxy.core.errors import InvalidUpload, NotSupported
from oci_proxy.core.storage import Upload
from oci_proxy.ecosystems.npm.names import is_dist_tag, is_version, tarball_name

_NOT_STORED = {"readme", "readmeFilename", "dist"}
_KEPT_FROM_DIST = {"fileCount", "unpackedSize"}


def parse_publish(body: bytes) -> Upload:
    """Check everything that npm declares against the content of the tarball."""
    document = _read_json(body)
    package = document.get("name")
    if not isinstance(package, str):
        raise InvalidUpload("the package name is missing")
    if not document.get("_attachments"):
        raise NotSupported("only publishing is supported: npm deprecate is not")

    version, metadata = _read_version(package, document)
    dist_tags = _read_dist_tags(version, document)
    tarball = _read_tarball(document)
    hashes = _check_hashes(tarball, metadata.get("dist"))
    _check_package_json(tarball, package, version)

    # Keep our own hashes: the declared ones may be missing.
    declared = metadata.get("dist") or {}
    dist = {key: value for key, value in declared.items() if key in _KEPT_FROM_DIST} | hashes
    stored = {key: value for key, value in metadata.items() if key not in _NOT_STORED}
    return Upload(
        package=package,
        version=version,
        tag=version,
        filename=tarball_name(package, version),
        content=tarball,
        metadata=stored | {"dist": dist},
        aliases=dist_tags,
        aliases_if_first=frozenset({"latest"}),
    )


def _read_json(body: bytes) -> dict[str, Any]:
    try:
        document = json.loads(body)
    except (ValueError, RecursionError) as error:
        raise InvalidUpload("the request body is not valid JSON") from error
    if not isinstance(document, dict):
        raise InvalidUpload("the request body must be a JSON object")
    return document


def _read_version(package: str, document: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Return the only version being published, and its metadata."""
    versions = document.get("versions")
    if not isinstance(versions, dict) or len(versions) != 1:
        raise InvalidUpload("exactly one version must be published at a time")
    [(version, metadata)] = versions.items()
    if not is_version(version):
        raise InvalidUpload(f"{version!r} is not a supported version ('+build' cannot be stored)")
    if not isinstance(metadata, dict):
        raise InvalidUpload("the version metadata must be a JSON object")
    if (metadata.get("name"), metadata.get("version")) != (package, version):
        raise InvalidUpload("the version metadata does not match the package")
    return version, metadata


def _read_dist_tags(version: str, document: dict[str, Any]) -> frozenset[str]:
    tags = document.get("dist-tags") or {}
    if not isinstance(tags, dict) or any(target != version for target in tags.values()):
        raise InvalidUpload("dist-tags must point to the version being published")
    for tag in tags:
        if not is_dist_tag(tag):
            raise InvalidUpload(f"{tag!r} is not a valid dist-tag")
    return frozenset(tags)


def _read_tarball(document: dict[str, Any]) -> bytes:
    attachments = document["_attachments"]
    if not isinstance(attachments, dict):
        raise InvalidUpload("the attachments must be a JSON object")
    # npm may attach a provenance bundle next to the tarball.
    tarballs = [value for name, value in attachments.items() if name.endswith(".tgz")]
    if len(tarballs) != 1:
        raise InvalidUpload("exactly one .tgz attachment is expected")
    try:
        return base64.b64decode(tarballs[0]["data"], validate=True)
    except (KeyError, TypeError, ValueError) as error:
        raise InvalidUpload("the tarball is not valid base64") from error


def _check_hashes(tarball: bytes, dist: Any) -> dict[str, str]:
    """Compare the declared hashes with the content, and return the real ones."""
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(tarball).digest()).decode()
    shasum = hashlib.sha1(tarball, usedforsecurity=False).hexdigest()
    if dist is not None:
        if not isinstance(dist, dict):
            raise InvalidUpload("dist must be a JSON object")
        if "integrity" in dist and integrity not in str(dist["integrity"]).split():
            raise InvalidUpload("the tarball does not match its integrity hash")
        if "shasum" in dist and dist["shasum"] != shasum:
            raise InvalidUpload("the tarball does not match its shasum")
    return {"integrity": integrity, "shasum": shasum}


def _check_package_json(tarball: bytes, name: str, version: str) -> None:
    """Raise unless the package.json inside declares this name and version."""
    try:
        package = json.loads(read_from_tarball(tarball, "package.json"))
        declared = (package.get("name"), package.get("version"))
    except (ValueError, AttributeError, RecursionError) as error:
        raise InvalidUpload("package.json in the tarball is not valid") from error
    if declared != (name, version):
        raise InvalidUpload("package.json in the tarball has a different name or version")
