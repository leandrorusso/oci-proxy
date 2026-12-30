import pytest

from oci_proxy.core.config import ConfigError, Settings
from oci_proxy.core.errors import InvalidName, InvalidUpload
from oci_proxy.ecosystems.maven import Maven
from oci_proxy.ecosystems.maven.layout import parse_path, repository
from oci_proxy.ecosystems.maven.pom import check_pom
from tests.support.maven import pom


def test_paths():
    jar = parse_path("com/acme/core/1.0/core-1.0-sources.jar.sha1")
    assert (jar.package, jar.version) == ("com.acme:core", "1.0")
    assert (jar.filename, jar.checksum) == ("core-1.0-sources.jar", "sha1")
    metadata = parse_path("com/acme/core/maven-metadata.xml")
    assert (metadata.package, metadata.version, metadata.checksum) == ("com.acme:core", None, None)
    assert parse_path("com/acme/core/1-SNAPSHOT/maven-metadata.xml").package is None
    assert parse_path("com/acme/core/1.0/other-1.0.jar").package is None
    assert parse_path("com/acme/core/1.0/core-1.01.jar").package is None


@pytest.mark.parametrize("path", ["", "a//b", "a/../b", "./a", "a/b:c/d", "a/%2e/b", "a/b\n/c"])
def test_malformed_paths(path):
    with pytest.raises(InvalidName):
        parse_path(path)


def test_repositories():
    assert repository("com.acme:core") == "maven-com.acme__core"
    for name in ("com.Acme:core", "com.acme:Core", "com:a__b", "com.acme:core_", "com..a:b"):
        with pytest.raises(InvalidName):
            repository(name)


@pytest.mark.parametrize("pattern", ["com.acme.*", "com.acme", "a:b:c"])
def test_patterns_without_artifact_are_refused(pattern):
    settings = Settings(
        OCI_REGISTRY="https://r.io", OCI_NAMESPACE="packages", private={"maven": (pattern,)}
    )
    with pytest.raises(ConfigError, match="MAVEN_PRIVATE"):
        Maven(None, settings)


def test_poms():
    check_pom(pom("com.acme", "core", "1.0"), "com.acme", "core", "1.0")
    parent = b"<parent><groupId>com.acme</groupId><version>1.0</version></parent>"
    child = b"<project>%s<artifactId>core</artifactId></project>" % parent
    check_pom(child, "com.acme", "core", "1.0")
    check_pom(pom("com.acme", "core", "${revision}"), "com.acme", "core", "1.0")


BOMB = b'<!DOCTYPE p [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><project>&b;</project>'
EXTERNAL = b'<!DOCTYPE p [<!ENTITY a SYSTEM "file:///etc/passwd">]><project>&a;</project>'


@pytest.mark.parametrize(
    "content",
    [b"", b"nope", BOMB, EXTERNAL, b"<project/>", pom("com.acme", "core", "2.0"),
     b"<project><parent><artifactId>core</artifactId></parent></project>",
     b"<?xml version='1.0' encoding='nope'?><project/>"],
)  # fmt: skip
def test_bad_poms(content):
    with pytest.raises(InvalidUpload):
        check_pom(content, "com.acme", "core", "1.0")
