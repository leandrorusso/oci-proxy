import pytest

from oci_proxy.core.errors import InvalidName
from oci_proxy.ecosystems.npm.names import (
    check_name,
    is_dist_tag,
    is_version,
    repository,
    version_in,
)


@pytest.mark.parametrize("name", ["lodash", "JSONStream", "@types/babel__core", "lodash.merge"])
def test_public_names_are_valid(name):
    assert check_name(name) == name


@pytest.mark.parametrize(
    "name", ["", "..", "@a", "@a/../b", "@/b", "@a/", "a/b", "@a/b\n", "a%2fb"]
)
def test_malformed_names(name):
    with pytest.raises(InvalidName):
        check_name(name)


def test_repository():
    assert repository("@acme/ui") == "npm-acme__ui"


@pytest.mark.parametrize("name", ["lib", "@a__b/c", "@a/b__c", "@A/b", "@a/_b", "@a/b_"])
def test_names_that_cannot_be_stored(name):
    with pytest.raises(InvalidName):
        repository(name)


def test_versions_and_dist_tags():
    assert all(map(is_version, ["1.0.0", "0.0.1-beta.1", "1.2.3-0a-b", "10.20.30"]))
    assert not any(map(is_version, ["1.0", "01.0.0", "1.0.0+b", "v1.0.0", "1.0.0-01", "1.0.0\n"]))
    assert all(map(is_dist_tag, ["latest", "next", "beta-2", "release_1"]))
    assert not any(map(is_dist_tag, ["1.0.0", "1.0.0-rc.1", "v1", "1.x", "x", "", "a b", "a/b"]))


def test_version_in_file_name():
    assert version_in("@acme/ui", "ui-1.2.0-rc.1.tgz") == "1.2.0-rc.1"
    assert version_in("@acme/ui", "other-1.2.0.tgz") is None
    assert version_in("@acme/ui", "1.2.0") is None
