import pytest

from oci_proxy.core.config import ConfigError, Settings

VALID = {"OCI_REGISTRY": "https://r.io", "OCI_NAMESPACE": "packages"}


def settings(**env):
    with pytest.MonkeyPatch.context() as patch:
        for key, value in (VALID | env).items():
            patch.setenv(key, value)
        return Settings.load(["npm"])


@pytest.mark.parametrize("host", ["docker.io", "https://index.docker.io/", "registry-1.docker.io"])
def test_docker_hub_is_strict_by_default(host):
    s = settings(OCI_REGISTRY=host, OCI_NAMESPACE="acme")
    assert s.registry_url == "https://registry-1.docker.io"
    assert s.require_private and not s.allow_create


def test_private_registry_defaults():
    s = settings(OCI_REGISTRY="http://registry:5000", OCI_NAMESPACE="team/packages")
    assert s.registry_url == "http://registry:5000"
    assert not s.require_private and s.allow_create and s.public_redirect


@pytest.mark.parametrize(
    "env",
    [
        {"OCI_REGISTRY": ""},
        {"OCI_NAMESPACE": ""},
        {"OCI_NAMESPACE": "../a"},
        {"OCI_REGISTRY": "docker.io", "OCI_NAMESPACE": "a/b"},
        {"OCI_REGISTRY": "https://u:p@r.io"},
        {"OCI_REGISTRY": "https://r.io/x"},
        {"OCI_REGISTRY": "ftp://r.io"},
        {"PUBLIC_URL": "packages.example.com"},
        {"MAX_BODY_MB": "-1"},
        {"ALLOW_CREATE": "maybe"},
    ],
)
def test_bad_values_are_refused(env):
    with pytest.raises(ConfigError):
        settings(**env)


def test_errors_do_not_reveal_passwords():
    with pytest.raises(ConfigError) as raised:
        settings(OCI_REGISTRY="https://user:s3cret@r.io")
    expected = "OCI_REGISTRY: must not contain credentials: each client sends its own"
    assert str(raised.value) == expected


def test_public_url_has_no_trailing_slash():
    assert settings(PUBLIC_URL="https://p.example.com/").public_url == "https://p.example.com"


def test_private_patterns():
    s = settings(NPM_PRIVATE="@Acme/*, @other/tool")
    assert s.is_private("npm", "@acme/ui") and s.is_private("npm", "@ACME/ui")
    assert s.is_private("npm", "@other/tool") and not s.is_private("npm", "@other/tools")
    assert not s.is_private("npm", "acme") and not s.is_private("pypi", "@acme/ui")
    assert not settings().is_private("npm", "@acme/ui")
