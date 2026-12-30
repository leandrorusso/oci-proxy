"""Names the repositories of every ecosystem.

Existing packages are found by these names: changing the rule would lose them.
"""

import hashlib
import re

from oci_proxy.core.errors import InvalidName


def repository_name(ecosystem: str, package: str, *parts: str) -> str:
    """npm, @acme/ui, acme, ui -> npm_acme_ui

    "_" only separates the parts, so two packages never share a repository. Docker Hub accepts
    just letters, digits, "-" and single "_": other names are simplified, and a hash of the
    package keeps them unique.
    """
    simple = tuple(re.sub(r"[^a-z0-9]+", "-", part.lower()).strip("-") for part in parts)
    if not all(simple):
        raise InvalidName(f"{package!r} cannot be stored: each part needs a letter or a digit")
    unique = () if simple == parts else (hashlib.sha256(package.encode()).hexdigest()[:12],)
    return "_".join((ecosystem, *simple, *unique))
