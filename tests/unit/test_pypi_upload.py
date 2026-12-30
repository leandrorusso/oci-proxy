import io
import zipfile

import httpx
import pytest

from oci_proxy.core.errors import InvalidUpload, NotSupported
from oci_proxy.ecosystems.pypi import upload as upload_module
from oci_proxy.ecosystems.pypi.upload import parse_publish
from tests.support.pypi import sdist, upload_form, wheel, wheel_name

NAME = "corp-lib"
WHEEL = wheel_name(NAME, "1.0")


def parse(filename=WHEEL, content=None, **fields):
    content = wheel(NAME, "1.0") if content is None else content
    request = httpx.Request(
        "POST", "http://x", **upload_form(NAME, "1.0", filename, content, **fields)
    )
    return parse_publish(request.headers["content-type"], request.read())


def test_valid_wheel_and_sdist():
    content = wheel(NAME, "1.0", requires_python=">=3.8")
    upload = parse(content=content)
    assert (upload.package, upload.version, upload.filename) == (NAME, "1.0", WHEEL)
    assert upload.content == content and upload.metadata["requires_python"] == ">=3.8"
    other = parse("corp_lib-1.0.tar.gz", sdist(NAME, "1.0"))
    assert other.version == "1.0" and other.tag != upload.tag


def test_large_files_stay_in_memory(monkeypatch):
    monkeypatch.setattr("tempfile.TemporaryFile", None)
    monkeypatch.setattr("tempfile.NamedTemporaryFile", None)
    out = io.BytesIO(wheel(NAME, "1.0"))
    with zipfile.ZipFile(out, "a", zipfile.ZIP_STORED) as archive:
        archive.writestr("big.bin", b"\r\n--x" * 600_000)
    content = out.getvalue()
    assert parse(content=content).content == content


@pytest.mark.parametrize(
    "filename, content, message",
    [
        (WHEEL, b"nope", "not a valid wheel"),
        (WHEEL, b"", "no file"),
        (WHEEL, wheel(NAME, "2.0"), "different name or version"),
        (WHEEL, wheel("corp-other", "1.0"), "different name or version"),
        (WHEEL, wheel(NAME, "1.0", requires_python="nope"), "metadata in the file is not valid"),
        ("corp_lib-1.0.tar.gz", b"nope", "not a valid .tar.gz"),
        ("corp_lib-1.0.zip", None, "only wheels"),
        ("../corp_lib-1.0-py3-none-any.whl", None, "invalid characters"),
        ('corp_lib-1.0-py3-none-"><b>.whl', None, "invalid characters|no file|not a valid"),
    ],
)
def test_bad_files(filename, content, message):
    with pytest.raises(InvalidUpload, match=message):
        parse(filename, content)


def test_bad_forms():
    with pytest.raises(InvalidUpload, match="SHA-256"):
        parse(sha256_digest="00")
    with pytest.raises(NotSupported):
        parse(**{":action": "submit"})
    with pytest.raises(InvalidUpload, match="multipart"):
        parse_publish("application/json", b"{}")
    with pytest.raises(InvalidUpload):
        parse_publish("multipart/form-data; boundary=x", b"garbage")


def test_metadata_size_is_limited(monkeypatch):
    monkeypatch.setattr(upload_module, "_MAX_METADATA", 10)
    with pytest.raises(InvalidUpload, match="too large"):
        parse()
