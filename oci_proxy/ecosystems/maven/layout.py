"""The Maven repository layout: what a path means.

com/acme/core/1.0/core-1.0.jar is a file, com/acme/core/maven-metadata.xml lists the versions,
and both have checksums next to them, such as core-1.0.jar.sha1.
"""

import re
from dataclasses import dataclass

from oci_proxy.core.errors import InvalidName

CHECKSUMS = ("md5", "sha1", "sha256", "sha512")
METADATA = "maven-metadata.xml"

_SEGMENT = re.compile(r"[^\s:%\\?#\x00-\x1f\x7f]+")
_PACKAGE = re.compile(r"[^\s:/]+:[^\s:/]+")

# One part of a storable name. "__" is reserved: it joins group and artifact.
_PART = r"[a-z0-9]+(?:(?:\.|_|-+)[a-z0-9]+)*"
_STORABLE = re.compile(rf"({_PART}):({_PART})")


@dataclass(frozen=True)
class Target:
    """What a path points to."""

    segments: tuple[str, ...]
    package: str | None = None  # "group:artifact", or None if the path is not a known one
    version: str | None = None  # None for the metadata
    filename: str = ""  # Without the checksum extension
    checksum: str | None = None  # "sha1" if the path is the checksum of the file


def parse_path(path: str) -> Target:
    """Split a path into its parts. Raises InvalidName if it is malformed."""
    segments = tuple(path.split("/"))
    if any(not _SEGMENT.fullmatch(part) or part in {".", ".."} for part in segments):
        raise InvalidName(f"{path!r} is not a valid Maven path")

    *folders, filename = segments
    checksum = None
    stem, _, extension = filename.rpartition(".")
    if extension in CHECKSUMS:
        filename, checksum = stem, extension

    if filename == METADATA and len(folders) >= 2 and not is_snapshot(folders[-1]):
        *group, artifact = folders
        return Target(segments, f"{'.'.join(group)}:{artifact}", None, filename, checksum)
    if len(folders) >= 3:
        *group, artifact, version = folders
        if filename.startswith((f"{artifact}-{version}.", f"{artifact}-{version}-")):
            return Target(segments, f"{'.'.join(group)}:{artifact}", version, filename, checksum)
    return Target(segments)


def possible_packages(segments: tuple[str, ...]) -> list[str]:
    """Return every package that a path could belong to, when it does not say which."""
    return [
        f"{'.'.join(segments[:i])}:{''.join(segments[i : i + 1])}"
        for i in range(1, len(segments) + 1)
    ]


def check_package(package: str) -> str:
    """Return the name if it is "group:artifact", or raise InvalidName."""
    if not _PACKAGE.fullmatch(package):
        raise InvalidName(f"{package!r} is not a valid Maven package: expected group:artifact")
    return package


def repository(package: str) -> str:
    """com.acme:core -> maven-com.acme__core"""
    match = _STORABLE.fullmatch(package)
    if not match:
        raise InvalidName(
            f"{package!r} cannot be stored: group and artifact need lowercase letters and digits, "
            "separated by '.', '-' or a single '_'"
        )
    group, artifact = match.groups()
    return f"maven-{group}__{artifact}"


def is_snapshot(version: str) -> bool:
    """Tell whether a version may change after being published. We do not store these."""
    return version.upper().endswith("-SNAPSHOT")
