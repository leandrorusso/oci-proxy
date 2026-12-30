"""Validates the form sent by twine, uv and poetry."""

import hashlib
import io
import lzma
import zipfile
import zlib

from oci_proxy.core.archive import read_from_tarball
from oci_proxy.core.errors import InvalidUpload, NotSupported
from oci_proxy.core.storage import Upload
from oci_proxy.ecosystems.pypi.form import parse_form
from oci_proxy.ecosystems.pypi.names import tag_of
from oci_proxy.ecosystems.pypi.standards import parse_core_metadata, parse_filename

_MAX_METADATA = 5 * 1024**2


def parse_publish(content_type: str, body: bytes) -> Upload:
    """Check that the form, the file name and the content declare the same release."""
    form = parse_form(content_type, body)
    if form.fields.get(":action") != "file_upload":
        raise NotSupported("only uploading files is supported")
    if not form.content:
        raise InvalidUpload("the form has no file")
    declared_hash = form.fields.get("sha256_digest")
    if declared_hash and declared_hash.lower() != hashlib.sha256(form.content).hexdigest():
        raise InvalidUpload("the file does not match its SHA-256 hash")

    try:
        release = parse_filename(form.filename)
    except ValueError as error:
        raise InvalidUpload(f"{form.filename!r}: {error}") from error
    raw_metadata = _read_metadata(form.filename, form.content)
    try:
        metadata = parse_core_metadata(raw_metadata)
        text = raw_metadata.decode()
    except ValueError as error:
        raise InvalidUpload(f"the metadata in the file is not valid: {error}") from error
    if metadata.release != release:
        raise InvalidUpload("the metadata in the file has a different name or version")

    return Upload(
        package=form.fields.get("name", ""),
        version=release.version,
        tag=tag_of(form.filename, release),
        filename=form.filename,
        content=form.content,
        metadata={"requires_python": metadata.requires_python, "core_metadata": text},
    )


def _read_metadata(filename: str, content: bytes) -> bytes:
    if filename.endswith(".tar.gz"):
        return read_from_tarball(content, "PKG-INFO")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as wheel:
            found = [
                name
                for name in wheel.namelist()
                if name.endswith(".dist-info/METADATA") and name.count("/") == 1
            ]
            if len(found) != 1:
                raise InvalidUpload("the wheel must have exactly one METADATA file")
            with wheel.open(found[0]) as file:
                metadata = file.read(_MAX_METADATA + 1)
    except (
        zipfile.BadZipFile, zlib.error, lzma.LZMAError,
        EOFError, OSError, RuntimeError, ValueError,
    ) as error:  # fmt: skip
        raise InvalidUpload("the file is not a valid wheel") from error
    if len(metadata) > _MAX_METADATA:
        raise InvalidUpload("METADATA is too large")
    return metadata
