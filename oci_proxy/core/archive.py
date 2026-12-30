"""Looks inside a tarball without trusting it."""

import gzip
import io
import tarfile
import zlib

from oci_proxy.core.errors import InvalidUpload

_MAX_UNPACKED = 512 * 1024**2
_MAX_FILE = 5 * 1024**2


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


def read_from_tarball(tarball: bytes, filename: str) -> bytes:
    """Return a small file from the top folder, whatever the folder is called."""
    try:
        with tarfile.open(fileobj=_LimitedReader(tarball), mode="r|") as archive:
            for member in archive:
                parts = member.name.removeprefix("./").split("/")
                if len(parts) == 2 and parts[1] == filename and member.isfile():
                    if member.size > _MAX_FILE:
                        raise InvalidUpload(f"{filename} is too large")
                    content = archive.extractfile(member)
                    assert content is not None  # Always set for regular files.
                    return content.read()
    except (tarfile.TarError, zlib.error, EOFError, OSError, ValueError) as error:
        raise InvalidUpload("the file is not a valid .tar.gz archive") from error
    raise InvalidUpload(f"the archive has no {filename}")
