"""How Python packages and files map to OCI."""

import hashlib

from oci_proxy.core.errors import InvalidUpload
from oci_proxy.ecosystems.pypi.standards import Release

_MAX_TAG = 128


def repository(package: str) -> str:
    """acme-utils -> pypi-acme-utils"""
    return f"pypi-{package}"


def tag_of(filename: str, release: Release) -> str:
    """Return the version followed by a hash: a version has many files."""
    # A tag cannot contain "+" and "!". The hash keeps the result unique.
    version = release.version.replace("+", "-").replace("!", "_")
    tag = f"{version}-{hashlib.sha256(filename.encode()).hexdigest()[:12]}"
    if len(tag) > _MAX_TAG:
        raise InvalidUpload("the version is too long to be stored")
    return tag
