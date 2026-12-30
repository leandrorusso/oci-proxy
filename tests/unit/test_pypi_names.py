import pytest

from oci_proxy.core.config import ConfigError, Settings
from oci_proxy.core.errors import InvalidName, InvalidUpload, NotFound
from oci_proxy.ecosystems.pypi import Pypi


def pypi(*patterns):
    settings = Settings(
        OCI_REGISTRY="https://r.io", OCI_NAMESPACE="packages", private={"pypi": patterns}
    )
    return Pypi(None, settings)


def test_private_names_ignore_spelling():
    for name in ("acme-utils", "Acme.Utils", "acme__utils", "ACME_UTILS"):
        location = pypi("acme-*").locate(name)
        assert location.package == "acme-utils" and location.repository == "pypi_acme-utils"
    assert pypi("acme-*").locate("requests") is None


@pytest.mark.parametrize("pattern", ["acme_*", "acme.tool", "acme--tool"])
def test_patterns_that_match_nothing_are_refused(pattern):
    with pytest.raises(ConfigError, match="PYPI_PRIVATE"):
        pypi(pattern)


@pytest.mark.parametrize("name", ["", "-a", "a-", "a/b", "a\n", ".."])
def test_malformed_names(name):
    with pytest.raises(InvalidName):
        pypi().normalize(name)


def test_tags():
    tag_for = pypi().tag_for
    wheel, sdist = "acme-1!2.0+x.1-py3-none-any.whl", "acme-1!2.0+x.1.tar.gz"
    assert tag_for("acme", wheel).startswith("1_2.0-x.1-")
    assert tag_for("acme", wheel) != tag_for("acme", sdist)
    for filename in ("other-1.0.tar.gz", "acme-1.0.exe", "acme"):
        with pytest.raises(NotFound):
            tag_for("acme", filename)
    with pytest.raises(InvalidUpload, match="cannot be stored"):
        tag_for("acme", f"acme-1.0+{'x' * 200}.tar.gz")
