"""Who can read and write what: always the registry's decision."""

import pytest

from tests.support.processes import running_proxy
from tests.support.users import PASSWORDS, encoded


def test_login_returns_working_token(env):
    path, body = "/npm/-/user/org.couchdb.user:writer", {"name": "writer"}
    answer = env.request("PUT", path, None, json=body | {"password": PASSWORDS["writer"]})
    assert answer.status_code == 201 and answer.json()["token"] == encoded("writer")
    assert env.request("GET", "/npm/-/whoami").json() == {"username": "writer"}
    assert env.request("GET", "/npm/-/whoami", None).status_code == 401
    if env.mode != "open":
        assert env.request("PUT", path, None, json=body | {"password": "no"}).status_code == 401


def test_cache_is_not_shared_between_users(env):
    if env.mode == "open":
        pytest.skip("an open registry has nothing to protect")
    name, file = "@corp/secret", "/npm/@corp/secret/-/secret-1.0.0.tgz"
    assert env.publish(name, "1.0.0", user=None).status_code == 401
    assert env.publish(name, "1.0.0").status_code == 201

    # The writer fills the cache first.
    for path in (f"/npm/{name}", file):
        assert env.request("GET", path, "writer").status_code == 200
        assert env.request("GET", path, "reader").status_code == 200
        for method in ("GET", "HEAD"):
            assert env.request(method, path, None).status_code == 401
            if env.mode == "token":  # htpasswd has no per-repository permissions.
                assert env.request(method, path, "outsider").status_code in {401, 404}


def test_only_writers_publish(env):
    if env.mode != "token":
        pytest.skip("only token mode has per-user permissions")
    assert env.publish("@corp/guarded", "1.0.0").status_code == 201
    for user in ("reader", "outsider"):
        assert env.publish("@corp/guarded", "1.0.1", user=user).status_code in {401, 403}
        path = "/npm/-/package/@corp/guarded/dist-tags/stolen"
        assert env.request("PUT", path, user, json="1.0.0").status_code in {401, 403}
    assert env.versions("@corp/guarded") == ["1.0.0"]


def test_docker_hub_guard(env):
    """The protections that are on by default for Docker Hub."""
    strict = {"REQUIRE_PRIVATE": "true", "ALLOW_CREATE": "false"}
    with running_proxy(env.tmp, env.registry_url, **strict) as url:
        assert env.publish("@corp/guard", "1.0.0", base=url).status_code == 403
        assert env.publish("@corp/guard", "1.0.0").status_code == 201
        answer = env.publish("@corp/guard", "1.0.1", base=url)
        if env.mode == "open":
            assert answer.status_code == 403 and "public" in answer.json()["error"]
        else:
            assert answer.status_code == 201
