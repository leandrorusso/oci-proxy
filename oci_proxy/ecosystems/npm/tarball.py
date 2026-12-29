"""Looks inside a tarball without trusting it."""

import gzip
import io
import json
import tarfile
import zlib

from oci_proxy.core.errors import InvalidUpload

_MAX_UNPACKED = 512 * 1024**2
_MAX_PACKAGE_JSON = 5 * 1024**2


class _LimitedReader(io.RawIOBase):
    """Decompresses up to a limit, so that a small file cannot fill the memory."""

    def __init__(self, compressed: bytes) -> None:
        self._source = gzip.GzipFile(fileobj=io.BytesIO(compressed))
        self._remaining = _MAX_UNPACKED

    def read(self, size: int = -1) -> bytes:
        data = self._source.read(size)
        self._remaining -= len(data)
        if self._remaining < 0:
            raise InvalidUpload("the unpacked package is too large")
        return data


def check_tarball(tarball: bytes, name: str, version: str) -> None:
    """Raise unless the package.json inside declares this name and version."""
    try:
        with tarfile.open(fileobj=_LimitedReader(tarball), mode="r|") as archive:
            package = json.loads(_read_package_json(archive))
        declared = (package.get("name"), package.get("version"))
    except (
        tarfile.TarError, zlib.error, EOFError, OSError,
        ValueError, AttributeError, RecursionError,
    ) as error:  # fmt: skip
        raise InvalidUpload("the attachment is not a valid npm tarball") from error
    if declared != (name, version):
        raise InvalidUpload("package.json in the tarball has a different name or version")


def _read_package_json(archive: tarfile.TarFile) -> bytes:
    for member in archive:
        # The top folder is usually "package", but npm accepts any name.
        parts = member.name.removeprefix("./").split("/")
        if len(parts) == 2 and parts[1] == "package.json" and member.isfile():
            if member.size > _MAX_PACKAGE_JSON:
                raise InvalidUpload("package.json is too large")
            content = archive.extractfile(member)
            assert content is not None  # Always set for regular files.
            return content.read()
    raise InvalidUpload("the tarball has no package.json")
