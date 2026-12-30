"""What every ecosystem must guarantee."""

import httpx
import pytest

from tests.support.ecosystems import ALL
from tests.support.processes import running_proxy
from tests.support.users import encoded

MANIFEST = "application/vnd.oci.image.manifest.v1+json"


@pytest.fixture(params=ALL.values(), ids=ALL.keys())
def eco(request):
    return request.param


# --- Storage -----------------------------------------------------------


def test_files_come_back_byte_for_byte(env, eco):
    content = eco.build("bytes", "1.0.0")
    assert eco.publish(env, eco.package("bytes"), "1.0.0", content).status_code == 201
    path = eco.file("bytes", "1.0.0")
    assert env.request("GET", path).content == content
    head = env.request("HEAD", path)
    assert head.status_code == 200 and head.headers["content-length"] == str(len(content))


def test_files_are_immutable(env, eco):
    package, original = eco.package("fixed"), eco.build("fixed", "1.0.0")
    assert eco.publish(env, package, "1.0.0", original).status_code == 201
    evil = eco.build("fixed", "1.0.0", "evil")
    assert eco.publish(env, package, "1.0.0", evil).status_code == 409
    assert env.request("GET", eco.file("fixed", "1.0.0")).content == original


def test_foreign_images_are_ignored(env, eco):
    """Someone pushes an ordinary image into the package's repository."""
    if env.mode == "token":
        pytest.skip("pushing directly needs a token: the other modes are enough")
    assert eco.publish(env, eco.package("mixed"), "1.0.0").status_code == 201
    base = f"{env.registry_url}/v2/packages/{eco.repository('mixed')}"
    headers = {"Authorization": f"Basic {encoded('writer')}"}
    tags = httpx.get(f"{base}/tags/list", headers=headers).json()["tags"]
    url = f"{base}/manifests/{tags[0]}"
    manifest = httpx.get(url, headers=headers | {"Accept": MANIFEST}).json()
    manifest["config"]["mediaType"] = "application/vnd.oci.image.config.v1+json"
    pushed = httpx.put(
        f"{base}/manifests/2.0.0", headers=headers | {"Content-Type": MANIFEST}, json=manifest
    )
    assert pushed.status_code == 201
    assert eco.versions(env, "mixed") == ["1.0.0"]


# --- Access ------------------------------------------------------------


def test_cache_is_not_shared_between_users(env, eco):
    if env.mode == "open":
        pytest.skip("an open registry has nothing to protect")
    package = eco.package("secret")
    assert eco.publish(env, package, "1.0.0", user=None).status_code == 401
    assert eco.publish(env, package, "1.0.0").status_code == 201

    # The writer fills the cache first.
    for path in (eco.listing("secret"), eco.file("secret", "1.0.0")):
        assert env.request("GET", path, "writer").status_code == 200
        assert env.request("GET", path, "reader").status_code == 200
        assert env.request("GET", path, None).status_code == 401
        if env.mode == "token":  # htpasswd has no per-repository permissions.
            assert env.request("GET", path, "outsider").status_code in {401, 404}
    assert env.request("HEAD", eco.file("secret", "1.0.0"), None).status_code == 401


def test_only_writers_publish(env, eco):
    if env.mode != "token":
        pytest.skip("only token mode has per-user permissions")
    package = eco.package("guarded")
    assert eco.publish(env, package, "1.0.0").status_code == 201
    for user in ("reader", "outsider"):
        assert eco.publish(env, package, "1.0.1", user=user).status_code in {401, 403}
    assert eco.versions(env, "guarded") == ["1.0.0"]


def test_docker_hub_guard(env, eco):
    """The protections that are on by default for Docker Hub."""
    package = eco.package("hub")
    strict = {"REQUIRE_PRIVATE": "true", "ALLOW_CREATE": "false"}
    with running_proxy(env.tmp, env.registry_url, **strict) as url:
        assert eco.publish(env, package, "1.0.0", base=url).status_code == 403
        assert eco.publish(env, package, "1.0.0").status_code == 201
        answer = eco.publish(env, package, "1.0.1", base=url)
        if env.mode == "open":
            assert answer.status_code == 403 and "public" in answer.json()["error"]
        else:
            assert answer.status_code == 201


# --- Private and public names ------------------------------------------


def test_public_names_are_redirected_and_cannot_be_published(env, eco):
    prefix = eco.listing("x").split("/")[1]
    for path in eco.public_paths:
        answer = env.request("GET", f"/{prefix}{path}?secret=1")
        assert answer.status_code == 302
        assert answer.headers["location"] == eco.public_url + path
    public = eco.package("x").replace("corp", "other")
    assert eco.publish(env, public, "1.0.0").status_code == 403


def test_missing_private_package_is_not_redirected(env, eco):
    for path in (eco.listing("missing"), eco.file("missing", "1.0.0")):
        assert env.request("GET", path).status_code == 404


def test_redirect_and_body_limit_are_configurable(env, eco):
    options = {"PUBLIC_REDIRECT": "false", "MAX_BODY_MB": "1"}
    prefix = eco.listing("x").split("/")[1]
    with running_proxy(env.tmp, env.registry_url, **options) as url:
        path = f"/{prefix}{eco.public_paths[0]}"
        assert env.request("GET", path, base=url).status_code == 404
        big = b" " * 1_100_000
        assert eco.publish(env, eco.package("big"), "1.0.0", big, base=url).status_code == 413
