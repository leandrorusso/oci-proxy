"""Client for the Docker registry: the only code that talks to it.

Nothing of httpx, or of a library that may replace it, appears in what this package offers.
"""

from oci_proxy.core.registry.client import MANIFEST_TYPE, Registry, sha256_digest
from oci_proxy.core.registry.credentials import Credentials
from oci_proxy.core.registry.download import Download

__all__ = ["MANIFEST_TYPE", "Credentials", "Download", "Registry", "sha256_digest"]
