"""The Python packaging standards. The only module that knows the packaging library."""

import re
from dataclasses import dataclass

from packaging.metadata import parse_email
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name, parse_sdist_filename, parse_wheel_filename
from packaging.version import Version

# The library accepts any character in some parts of a wheel name.
_SAFE_FILENAME = re.compile(r"[A-Za-z0-9._+!-]+")


@dataclass(frozen=True)
class Release:
    """A normalized package name and version."""

    package: str
    version: str


@dataclass(frozen=True)
class CoreMetadata:
    """The parts of a METADATA or PKG-INFO file that we use."""

    release: Release
    requires_python: str | None


def normalize_name(name: str) -> str:
    """Acme.Utils -> acme-utils (PEP 503). Raises ValueError."""
    return canonicalize_name(name, validate=True)


def parse_filename(filename: str) -> Release:
    """Read the name and version of a wheel or a .tar.gz sdist. Raises ValueError."""
    if not _SAFE_FILENAME.fullmatch(filename):
        raise ValueError("invalid characters in the file name")
    if filename.endswith(".whl"):
        name, version, *_ = parse_wheel_filename(filename)
    elif filename.endswith(".tar.gz"):
        name, version = parse_sdist_filename(filename)
    else:
        raise ValueError("only wheels and .tar.gz sdists are supported")
    return Release(name, str(version))


def parse_core_metadata(content: bytes) -> CoreMetadata:
    """Read a METADATA or PKG-INFO file. Raises ValueError."""
    fields, _ = parse_email(content)
    if "name" not in fields or "version" not in fields:
        raise ValueError("the name or the version is missing")
    requires_python = fields.get("requires_python")
    if requires_python is not None:
        SpecifierSet(requires_python)  # An invalid one would break the installers.
    release = Release(normalize_name(fields["name"]), str(Version(fields["version"])))
    return CoreMetadata(release, requires_python)
