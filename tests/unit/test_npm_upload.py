import gzip
import json

import pytest

from oci_proxy.core.errors import InvalidUpload, NotSupported
from oci_proxy.ecosystems.npm import tarball as tarball_module
from oci_proxy.ecosystems.npm.upload import parse_publish
from tests.support.npm import publish_body, tarball

NAME = "@corp/lib"


def parse(body):
    return parse_publish(NAME, json.dumps(body).encode())


def test_valid_upload():
    upload = parse(publish_body(NAME, "1.0.0", tag="next"))
    assert (upload.tag, upload.filename) == ("1.0.0", "lib-1.0.0.tgz")
    assert upload.aliases == {"next"} and upload.aliases_if_first == {"latest"}
    assert upload.metadata["dist"].keys() == {"integrity", "shasum"}


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda b: b["versions"]["1.0.0"]["dist"].update(integrity="sha512-AA"), "integrity"),
        (lambda b: b["versions"]["1.0.0"]["dist"].update(shasum="00"), "shasum"),
        (lambda b: b["versions"]["1.0.0"].update(dist=[]), "dist"),
        (lambda b: b["versions"]["1.0.0"].update(version="2.0.0"), "does not match"),
        (lambda b: b.update(name="@corp/other"), "does not match"),
        (lambda b: b.update(versions={}), "exactly one version"),
        (lambda b: b.update({"dist-tags": {"v1": "1.0.0"}}), "dist-tag"),
        (lambda b: b.update({"dist-tags": {"latest": "2.0.0"}}), "dist-tags"),
        (lambda b: b.update(_attachments={"a.tgz": {"data": "?"}}), "base64"),
        (lambda b: b.update(_attachments={"a.tgz": None}), "base64"),
    ],
)
def test_inconsistent_documents(change, message):
    body = publish_body(NAME, "1.0.0")
    change(body)
    with pytest.raises(InvalidUpload, match=message):
        parse(body)


def test_deprecate_is_explained():
    with pytest.raises(NotSupported, match="deprecate"):
        parse(publish_body(NAME, "1.0.0") | {"_attachments": {}})


@pytest.mark.parametrize(
    "content",
    [b"nope", gzip.compress(b"nope"), tarball(NAME, "1.0.0")[:40], tarball(NAME, "6.6.6")],
)
def test_bad_tarballs(content):
    with pytest.raises(InvalidUpload):
        parse(publish_body(NAME, "1.0.0", content=content))


def test_decompression_is_limited(monkeypatch):
    big = tarball(NAME, "1.0.0", description="x" * 100_000)
    assert len(big) < 2000
    monkeypatch.setattr(tarball_module, "_MAX_PACKAGE_JSON", 50_000)
    with pytest.raises(InvalidUpload, match="package.json is too large"):
        parse(publish_body(NAME, "1.0.0", content=big))
    monkeypatch.setattr(tarball_module, "_MAX_UNPACKED", 50_000)
    monkeypatch.setattr(tarball_module, "_MAX_PACKAGE_JSON", 10**9)
    with pytest.raises(InvalidUpload, match="unpacked package is too large"):
        parse(publish_body(NAME, "1.0.0", content=big))
