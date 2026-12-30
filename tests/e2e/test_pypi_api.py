"""Python requests that have no equivalent in other ecosystems."""

import hashlib

from tests.support.pypi import metadata, sdist, upload_form, wheel, wheel_name

JSON = {"Accept": "application/vnd.pypi.simple.v1+json, text/html;q=0.1"}


def upload(env, name, version, filename=None, content=None):
    content = content or wheel(name, version)
    form = upload_form(name, version, filename or wheel_name(name, version), content)
    return env.request("POST", "/pypi/legacy/", **form)


def test_a_version_has_many_files(env):
    name = "corp-many"
    assert upload(env, name, "1.0").status_code == 201
    answer = upload(env, name, "1.0", "corp_many-1.0.tar.gz", sdist(name, "1.0"))
    assert answer.status_code == 201
    index = env.request("GET", f"/pypi/simple/{name}/", headers=JSON)
    assert index.headers["content-type"] == "application/vnd.pypi.simple.v1+json"
    assert index.json()["versions"] == ["1.0"]
    files = {file["filename"]: file for file in index.json()["files"]}
    assert files.keys() == {wheel_name(name, "1.0"), "corp_many-1.0.tar.gz"}
    assert "core-metadata" not in files["corp_many-1.0.tar.gz"]


def test_versions_that_are_not_valid_tags(env):
    for version in ("1!2.0+local.1", "2.0+local.1"):
        assert upload(env, "corp-epoch", version).status_code == 201
    index = env.request("GET", "/pypi/simple/corp-epoch/", headers=JSON).json()
    assert index["versions"] == ["1!2.0+local.1", "2.0+local.1"]
    for file in index["files"]:
        content = env.request("GET", file["url"].removeprefix(env.url)).content
        assert hashlib.sha256(content).hexdigest() == file["hashes"]["sha256"]


def test_metadata_without_the_wheel(env):
    name, filename = "corp-meta", wheel_name("corp-meta", "1.0")
    content = wheel(name, "1.0", requires_python=">=3.8,<4")
    assert upload(env, name, "1.0", content=content).status_code == 201
    path = f"/pypi/files/{name}/{filename}.metadata"
    answer = env.request("GET", path)
    assert answer.content == metadata(name, "1.0", ">=3.8,<4")

    [file] = env.request("GET", f"/pypi/simple/{name}/", headers=JSON).json()["files"]
    assert file["requires-python"] == ">=3.8,<4"
    assert file["core-metadata"]["sha256"] == hashlib.sha256(answer.content).hexdigest()
    html = env.request("GET", f"/pypi/simple/{name}/")
    assert html.headers["content-type"].startswith("text/html")
    assert 'data-requires-python="&gt;=3.8,&lt;4"' in html.text

    # The cache is full by now: strangers must not read it.
    if env.mode != "open":
        assert env.request("GET", path, None).status_code == 401
    if env.mode == "token":
        assert env.request("GET", path, "outsider").status_code in {401, 404}


def test_names_are_normalized(env):
    content = wheel("Corp.Mixed_Case", "1.0")
    answer = upload(env, "Corp.Mixed_Case", "1.0", "Corp.Mixed_Case-1.0-py3-none-any.whl", content)
    assert answer.status_code == 201
    for name in ("corp-mixed-case", "Corp_Mixed.Case"):
        assert env.request("GET", f"/pypi/simple/{name}/").status_code == 200
