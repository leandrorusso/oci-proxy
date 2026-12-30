"""Maven requests that have no equivalent in other ecosystems."""

import hashlib

import pytest

from tests.support.maven import file_path, pom


def put(env, path, content=b"content", **options):
    return env.request("PUT", f"/maven/{path}", content=content, **options)


def get(env, path, user="writer"):
    return env.request("GET", f"/maven/{path}", user)


def test_a_version_has_many_files(env):
    package = "com.corp:many"
    assert put(env, file_path(package, "1.0", "pom"), pom("com.corp", "many", "1.0")).is_success
    for path in (file_path(package, "1.0"), file_path(package, "1.0", classifier="sources")):
        assert put(env, path, path.encode()).status_code == 201
        assert get(env, path).content == path.encode()
    # The same file name in another version is another file.
    assert put(env, "com/corp/many/1.0-sources/many-1.0-sources.jar", b"x").status_code == 201
    metadata = get(env, "com/corp/many/maven-metadata.xml")
    assert metadata.text.count("<version>") == 2
    assert "<release>1.0-sources</release>" in metadata.text


def test_checksums(env):
    path, content = file_path("com.corp:sums", "1.0"), b"some bytes"
    # Before the file there is nothing to compare.
    assert put(env, f"{path}.sha1", b"0").status_code in {400, 404}
    assert put(env, path, content).status_code == 201
    for name in ("md5", "sha1", "sha256", "sha512"):
        expected = hashlib.new(name, content).hexdigest()
        assert get(env, f"{path}.{name}").text == expected
        assert put(env, f"{path}.{name}", expected.encode()).status_code == 201
    assert put(env, f"{path}.sha1", b"0" * 40).status_code == 400
    metadata = "com/corp/sums/maven-metadata.xml"
    expected = hashlib.sha1(get(env, metadata).content).hexdigest()
    assert get(env, f"{metadata}.sha1").text == expected

    # The cache is full by now: strangers must not read it.
    if env.mode != "open":
        assert get(env, f"{path}.sha1", None).status_code == 401
        assert get(env, f"{metadata}.sha1", None).status_code == 401
    if env.mode == "token":
        assert get(env, f"{path}.sha1", "outsider").status_code in {401, 404}


def test_the_metadata_of_the_client_is_dropped(env):
    assert put(env, file_path("com.corp:meta", "1.0")).status_code == 201
    path = "com/corp/meta/maven-metadata.xml"
    assert put(env, path, b"<metadata/>").status_code == 201
    assert put(env, f"{path}.sha1", b"0" * 40).status_code == 201
    assert "<version>1.0</version>" in get(env, path).text
    if env.mode == "htpasswd":  # A token registry lets anonymous users in, to read.
        assert put(env, path, b"<metadata/>", user=None).status_code == 401


@pytest.mark.parametrize(
    "path",
    [
        "com/corp/maven-metadata.xml",  # A whole group
        "com/corp/ui/1.0-SNAPSHOT/maven-metadata.xml",
        "com/corp/ui/1.0/other-file.txt",
        "com/corp/ui",
        "com/corp",
        "com/corp/deep/group/ui/maven-metadata.xml.sha1",
    ],
)
def test_unusual_private_paths_are_not_redirected(env, path):
    assert get(env, path).status_code == 404


def test_similar_names_are_different_packages(env):
    for package in ("com.corp:same-name", "com.corp:Same-Name", "com.corp:same.name"):
        assert put(env, file_path(package, "1.0"), package.encode()).status_code == 201
    for package in ("com.corp:same-name", "com.corp:Same-Name", "com.corp:same.name"):
        assert get(env, file_path(package, "1.0")).content == package.encode()


def test_refused_uploads(env):
    snapshot = put(env, file_path("com.corp:ui", "1.0-SNAPSHOT"))
    assert snapshot.status_code == 405 and "SNAPSHOT" in snapshot.json()["error"]
    wrong = put(env, file_path("com.corp:ui", "1.0", "pom"), pom("com.corp", "other", "1.0"))
    assert wrong.status_code == 400 and "artifactId" in wrong.json()["error"]
    for path in ("com/corp/ui/1.0/other-1.0.jar", "com/../x"):
        assert put(env, path).status_code in {400, 404}
    assert get(env, "com/corp/ui/maven-metadata.xml").status_code == 404
