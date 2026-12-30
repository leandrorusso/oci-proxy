"""Private names never leave, public names are redirected."""

import pytest

from tests.support.npm import publish_body
from tests.support.processes import running_proxy


@pytest.mark.parametrize(
    "path",
    [
        "/lodash",
        "/JSONStream",
        "/@types%2fbabel__core",
        "/ms/-/ms-2.1.3.tgz",
        "/ms/2.1.3",
        "/@types/node/latest",
    ],
)
def test_public_packages_are_redirected(env, path):
    answer = env.request("GET", f"/npm{path}?secret=1")
    assert answer.status_code == 302
    expected = "https://registry.npmjs.org" + path.replace("%2f", "/")
    assert answer.headers["location"] == expected


@pytest.mark.parametrize(
    "path", ["/@corp%2fmissing", "/@corp/missing/-/missing-1.0.0.tgz", "/@corp/missing/1.0.0"]
)
def test_missing_private_package_is_not_redirected(env, path):
    assert env.request("GET", f"/npm{path}").status_code == 404


@pytest.mark.parametrize("name", ["@CORP%2fui", "@corp%2fa__b", "@corp%2f..%2fetc", "@corp"])
def test_unstorable_names_are_refused(env, name):
    assert env.request("GET", f"/npm/{name}").status_code == 400
    assert env.request("PUT", f"/npm/{name}", json={}).status_code == 400


def test_public_names_cannot_be_published(env):
    assert env.publish("@other/lib", "1.0.0").status_code == 403


def test_redirect_and_body_limit_are_configurable(env):
    options = {"PUBLIC_REDIRECT": "false", "MAX_BODY_MB": "1"}
    with running_proxy(env.tmp, env.registry_url, **options) as url:
        assert env.request("GET", "/npm/lodash", base=url).status_code == 404
        big = b" " * 1_100_000
        assert env.request("PUT", "/npm/@corp/big", base=url, content=big).status_code == 413
    tag = "/npm/-/package/@corp/big/dist-tags/next"
    assert env.request("PUT", tag, content=b" " * 2000).status_code == 413


def test_declared_name_must_match_the_url(env):
    body = publish_body("@corp/other", "1.0.0")
    answer = env.request("PUT", "/npm/@corp/ui", json=body)
    assert answer.status_code == 400 and "does not match the URL" in answer.json()["error"]
