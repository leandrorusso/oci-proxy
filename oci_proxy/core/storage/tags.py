"""Names the tags of ecosystems where a version has many files."""

import hashlib
import re

from oci_proxy.core.errors import InvalidUpload

_TAG = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,127}")


def file_tag(version: str, filename: str) -> str:
    """Return the version followed by a hash of the file name."""
    # A tag cannot contain "+" and "!". The hash keeps the result unique.
    readable = version.replace("+", "-").replace("!", "_")
    tag = f"{readable}-{hashlib.sha256(filename.encode()).hexdigest()[:12]}"
    if not _TAG.fullmatch(tag):
        raise InvalidUpload(f"the version {version!r} cannot be stored")
    return tag
