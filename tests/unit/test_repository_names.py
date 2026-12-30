import re

import pytest

from oci_proxy.core.errors import InvalidName
from oci_proxy.core.storage import repository_name
from oci_proxy.ecosystems.maven.layout import repository as maven
from oci_proxy.ecosystems.npm.names import repository as npm


def test_simple_names_are_readable():
    assert npm("@acme/ui") == "npm_acme_ui"
    assert npm("@acme/ui-kit") == "npm_acme_ui-kit"
    assert repository_name("pypi", "acme-utils", "acme-utils") == "pypi_acme-utils"


def test_the_hash_never_changes():
    """Published packages are found by this name."""
    assert maven("com.acme:core") == "maven_com-acme_core_0c3e71c57287"


def test_different_packages_never_share_a_repository():
    npm_names = ["@a/b-c", "@a-b/c", "@a/b.c", "@a/b_c", "@a/b__c", "@a/b--c", "@A/b-c", "@a/b-c-"]
    maven_names = ["com.a:b", "com-a:b", "com:a.b", "com:a-b", "com.A:b", "com_a:b", "com..a:b"]
    # A name that imitates the hash of another package.
    npm_names += ["@a/b-c-" + npm("@a/b.c").split("_")[-1]]
    repositories = [npm(name) for name in npm_names] + [maven(name) for name in maven_names]
    assert len(set(repositories)) == len(repositories)
    # What Docker Hub accepts.
    assert all(re.fullmatch(r"[a-z0-9]+(?:[_-][a-z0-9]+)*", name) for name in repositories)


@pytest.mark.parametrize("name", ["@a/_", "@__/b"])
def test_names_without_letters_or_digits(name):
    with pytest.raises(InvalidName):
        npm(name)
