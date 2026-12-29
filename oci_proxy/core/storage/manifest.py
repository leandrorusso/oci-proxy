"""Converts files to and from OCI manifests.

The media types and annotations below stay in the stored data forever: do not change them.
"""

import json
from datetime import UTC, datetime
from typing import Any

from oci_proxy.core.registry import MANIFEST_TYPE, sha256_digest
from oci_proxy.core.storage.models import Artifact, Location, Upload

_FILE_TYPE = "application/vnd.oci-proxy.file.v1"
_CREATED = "org.opencontainers.image.created"
_TITLE = "org.opencontainers.image.title"
_VERSION = "org.opencontainers.image.version"
# Tells the tag of the file from its aliases, which point to the same manifest.
_TAG = "vnd.oci-proxy.tag"


def build_manifest(location: Location, upload: Upload, config: bytes) -> bytes:
    """Describe an uploaded file."""
    created = datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    manifest = {
        "schemaVersion": 2,
        "mediaType": MANIFEST_TYPE,
        "artifactType": f"application/vnd.oci-proxy.{location.ecosystem}.v1",
        "config": {
            "mediaType": _config_type(location),
            "digest": sha256_digest(config),
            "size": len(config),
        },
        "layers": [
            {
                "mediaType": _FILE_TYPE,
                "digest": sha256_digest(upload.content),
                "size": len(upload.content),
                "annotations": {_TITLE: upload.filename},
            }
        ],
        "annotations": {
            _CREATED: created,
            _TITLE: location.package,
            _VERSION: upload.version,
            _TAG: upload.tag,
        },
    }
    return json.dumps(manifest).encode()


def is_ours(manifest: dict[str, Any], location: Location) -> bool:
    """Tell whether oci-proxy wrote this manifest, for this package."""
    config = manifest.get("config") or {}
    annotations = manifest.get("annotations") or {}
    return (
        config.get("mediaType") == _config_type(location)
        and annotations.get(_TITLE) == location.package
        and _TAG in annotations
    )


def read_artifact(manifest: dict[str, Any], metadata: dict[str, Any]) -> Artifact:
    """Rebuild a file description from a manifest of ours."""
    [layer] = manifest["layers"]
    annotations = manifest["annotations"]
    return Artifact(
        tag=annotations[_TAG],
        filename=layer["annotations"][_TITLE],
        digest=layer["digest"],
        size=layer["size"],
        created=annotations[_CREATED],
        metadata=metadata,
    )


def _config_type(location: Location) -> str:
    return f"application/vnd.oci-proxy.{location.ecosystem}.config.v1+json"
