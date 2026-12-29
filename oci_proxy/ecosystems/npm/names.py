"""npm names, versions and dist-tags, and how they map to OCI."""

import re

from semver import Version

from oci_proxy.core.errors import InvalidName

# --- Syntax ------------------------------------------------------------

# Any name npm accepts today or accepted in the past, such as "JSONStream".
_WORD = r"[A-Za-z0-9_~-][A-Za-z0-9._~-]*"
_NAME = re.compile(rf"(?:@{_WORD}/)?{_WORD}")

# One part of a storable name. "__" is reserved: it joins scope and name.
_PART = r"[a-z0-9]+(?:(?:\.|_|-+)[a-z0-9]+)*"
_STORABLE = re.compile(rf"@({_PART})/({_PART})")

_OCI_TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,127}")
# npm forbids dist-tags that read as a version range: "1", "v1.2", "1.x", "x".
_RANGE = re.compile(r"[vV]?(?:[0-9]+|[xX])(?:\.(?:[0-9]+|[xX])){0,2}(?:-[0-9A-Za-z.-]+)?")


# --- Names -------------------------------------------------------------


def check_name(name: str) -> str:
    """Return the name if npm could accept it, or raise InvalidName."""
    if not _NAME.fullmatch(name):
        raise InvalidName(f"{name!r} is not a valid npm package name")
    return name


def repository(package: str) -> str:
    """Return the repository of a private package, or raise InvalidName."""
    match = _STORABLE.fullmatch(package)
    if not match:
        raise InvalidName(
            f"{package!r} cannot be stored: private packages need a scope, and only lowercase "
            "letters and digits separated by '.', '-' or a single '_'"
        )
    scope, name = match.groups()
    return f"npm-{scope}__{name}"


# --- Versions and files ------------------------------------------------


def is_version(value: str) -> bool:
    """Tell whether a version can be stored."""
    # A tag cannot contain "+": this also excludes "+build" versions.
    return bool(_OCI_TAG.fullmatch(value)) and Version.is_valid(value)


def is_dist_tag(value: str) -> bool:
    """Tell whether a dist-tag can be stored. Never true for a version."""
    return bool(_OCI_TAG.fullmatch(value) and not _RANGE.fullmatch(value))


def tarball_name(package: str, version: str) -> str:
    """@acme/ui, 1.2.0 -> ui-1.2.0.tgz"""
    return f"{package.split('/')[-1]}-{version}.tgz"


def version_in(package: str, filename: str) -> str | None:
    """Return the version in a file name, or None if the file is not of this package."""
    prefix = f"{package.split('/')[-1]}-"
    version = filename.removeprefix(prefix).removesuffix(".tgz")
    is_match = is_version(version) and filename == tarball_name(package, version)
    return version if is_match else None
