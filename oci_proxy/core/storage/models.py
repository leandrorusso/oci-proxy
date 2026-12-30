"""The data exchanged between the ecosystems and the store."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Location:
    """Where a package lives."""

    ecosystem: str
    package: str  # Normalized package name
    repository: str  # Without the namespace


@dataclass(frozen=True)
class Upload:
    """One published file, already validated by the ecosystem."""

    package: str  # As declared by the client, not normalized
    version: str
    tag: str  # OCI tag, unique for this file
    filename: str
    content: bytes
    metadata: dict[str, Any]  # Stored as the OCI config blob
    aliases: frozenset[str] = frozenset()  # Extra tags, such as npm dist-tags
    aliases_if_first: frozenset[str] = frozenset()  # Added when the package is new


@dataclass(frozen=True)
class Artifact:
    """One file read back from the registry."""

    tag: str
    filename: str
    digest: str
    size: int
    created: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class Listing:
    """All the files of a package that this user may see."""

    package: str
    artifacts: tuple[Artifact, ...]
    aliases: dict[str, str]  # Alias -> tag
