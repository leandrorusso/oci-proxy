"""Builds the list of files of a package, as HTML (PEP 503) and JSON (PEP 691)."""

import hashlib
from html import escape
from typing import Any
from urllib.parse import quote

from fastapi import Request, Response
from fastapi.responses import HTMLResponse, JSONResponse

from oci_proxy.core.storage import Artifact, Listing
from oci_proxy.ecosystems.pypi.standards import parse_filename

_JSON = "application/vnd.pypi.simple.v1+json"


def render_index(listing: Listing, base_url: str, request: Request) -> Response:
    """Describe every file, in the format that the client asks for."""
    files = [_describe(artifact, listing.package, base_url) for artifact in listing.artifacts]
    headers = {"Cache-Control": "private, no-cache", "Vary": "Accept, Authorization"}
    if _JSON in request.headers.get("accept", ""):
        document = {
            "meta": {"api-version": "1.1"},
            "name": listing.package,
            "versions": sorted({parse_filename(file["filename"]).version for file in files}),
            "files": files,
        }
        return JSONResponse(document, headers=headers, media_type=_JSON)
    return HTMLResponse(_html(listing.package, files), headers=headers)


def core_metadata(artifact: Artifact) -> bytes | None:
    """Return the METADATA file of a wheel. The one of an sdist may change when it is built."""
    if not artifact.filename.endswith(".whl"):
        return None
    content: str = artifact.metadata["core_metadata"]
    return content.encode()


def _describe(artifact: Artifact, package: str, base_url: str) -> dict[str, Any]:
    """Describe one file, as in PEP 691."""
    file: dict[str, Any] = {
        "filename": artifact.filename,
        "url": f"{base_url}/files/{package}/{quote(artifact.filename)}",
        "hashes": {"sha256": artifact.digest.removeprefix("sha256:")},
        "size": artifact.size,
        "upload-time": artifact.created,
    }
    if requires_python := artifact.metadata["requires_python"]:
        file["requires-python"] = requires_python
    if metadata := core_metadata(artifact):
        file["core-metadata"] = {"sha256": hashlib.sha256(metadata).hexdigest()}
    return file


def _html(package: str, files: list[dict[str, Any]]) -> str:
    lines = [
        "<!DOCTYPE html>",
        '<html><head><meta name="pypi:repository-version" content="1.1">',
        f"<title>Links for {escape(package)}</title></head><body>",
    ]
    for file in files:
        attributes = {"href": f"{file['url']}#sha256={file['hashes']['sha256']}"}
        if "requires-python" in file:
            attributes["data-requires-python"] = file["requires-python"]
        if "core-metadata" in file:
            attributes["data-core-metadata"] = f"sha256={file['core-metadata']['sha256']}"
        rendered = " ".join(f'{key}="{escape(value)}"' for key, value in attributes.items())
        lines.append(f"<a {rendered}>{escape(file['filename'])}</a><br>")
    return "\n".join([*lines, "</body></html>"])
