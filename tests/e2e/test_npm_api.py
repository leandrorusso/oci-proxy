"""npm requests that have no equivalent in other ecosystems."""

import pytest

from tests.support.npm import publish_body
from tests.support.users import PASSWORDS, encoded


def test_login_returns_working_token(env):
    path, body = "/npm/-/user/org.couchdb.user:writer", {"name": "writer"}
    answer = env.request("PUT", path, None, json=body | {"password": PASSWORDS["writer"]})
    assert answer.status_code == 201 and answer.json()["token"] == encoded("writer")
    assert env.request("GET", "/npm/-/whoami").json() == {"username": "writer"}
    assert env.request("GET", "/npm/-/whoami", None).status_code == 401
    if env.mode != "open":
        assert env.request("PUT", path, None, json=body | {"password": "no"}).status_code == 401


def test_first_version_is_always_latest(env):
    env.publish("@corp/first", "1.0.0-rc.1", tag="next")
    env.publish("@corp/first", "1.0.0-rc.2", tag="next")
    tags = env.request("GET", "/npm/-/package/@corp%2ffirst/dist-tags").json()
    assert tags == {"next": "1.0.0-rc.2", "latest": "1.0.0-rc.1"}


def test_dist_tags_are_protected(env):
    assert env.publish("@corp/tagged", "1.0.0").status_code == 201
    tags = "/npm/-/package/@corp/tagged/dist-tags"
    # A dist-tag request must not move or delete the tag of a version.
    assert env.request("PUT", f"{tags}/1.0.0", json="1.0.0").status_code == 400
    assert env.request("DELETE", f"{tags}/1.0.0").status_code == 400
    assert env.request("PUT", f"{tags}/next", content=b" " * 2000).status_code == 413
    if env.mode == "token":
        for user in ("reader", "outsider"):
            answer = env.request("PUT", f"{tags}/stolen", user, json="1.0.0")
            assert answer.status_code in {401, 403}


def test_scopes_do_not_collide(env):
    assert env.publish("@one/lib", "1.0.0").status_code == 201
    assert env.publish("@two/lib", "9.9.9").status_code == 201
    assert list(env.request("GET", "/npm/@one/lib").json()["versions"]) == ["1.0.0"]


@pytest.mark.parametrize(
    "path", ["/JSONStream", "/@types%2fbabel__core", "/ms/2.1.3", "/@types/node/latest"]
)
def test_public_names_and_versions_are_redirected(env, path):
    answer = env.request("GET", f"/npm{path}")
    assert answer.status_code == 302
    assert answer.headers["location"] == "https://registry.npmjs.org" + path.replace("%2f", "/")


@pytest.mark.parametrize("name", ["@corp%2f_", "@corp%2f..%2fetc", "@corp"])
def test_unstorable_names_are_refused(env, name):
    assert env.request("GET", f"/npm/{name}").status_code == 400
    assert env.request("PUT", f"/npm/{name}", json={}).status_code == 400


@pytest.mark.parametrize("path", ["@CORP%2fui", "@corp%2fa__b", "@corp/missing/1.0.0"])
def test_unusual_private_names_are_not_redirected(env, path):
    assert env.request("GET", f"/npm/{path}").status_code == 404


def test_declared_name_must_match_the_url(env):
    answer = env.request("PUT", "/npm/@corp/ui", json=publish_body("@corp/other", "1.0.0"))
    assert answer.status_code == 400 and "does not match the URL" in answer.json()["error"]
