"""What ends up in the registry, and what comes back."""

import httpx
import pytest

from tests.support.npm import tarball
from tests.support.users import encoded

MANIFEST = "application/vnd.oci.image.manifest.v1+json"


def test_files_come_back_byte_for_byte(env):
    content = tarball("@corp/bytes", "1.0.0")
    assert env.publish("@corp/bytes", "1.0.0", content=content).status_code == 201
    path = "/npm/@corp/bytes/-/bytes-1.0.0.tgz"
    assert env.request("GET", path).content == content
    head = env.request("HEAD", path)
    assert head.status_code == 200 and head.headers["content-length"] == str(len(content))


def test_versions_are_immutable(env):
    evil = tarball("@corp/fixed", "1.0.0", "evil")
    assert env.publish("@corp/fixed", "1.0.0").status_code == 201
    assert env.publish("@corp/fixed", "1.0.0", content=evil).status_code == 409
    # Nor can a dist-tag request move or delete the tag of a version.
    path = "/npm/-/package/@corp/fixed/dist-tags/1.0.0"
    assert env.request("PUT", path, json="1.0.0").status_code == 400
    assert env.request("DELETE", path).status_code == 400


def test_first_version_is_always_latest(env):
    env.publish("@corp/first", "1.0.0-rc.1", tag="next")
    env.publish("@corp/first", "1.0.0-rc.2", tag="next")
    tags = env.request("GET", "/npm/-/package/@corp%2ffirst/dist-tags").json()
    assert tags == {"next": "1.0.0-rc.2", "latest": "1.0.0-rc.1"}


def test_scopes_do_not_collide(env):
    assert env.publish("@one/lib", "1.0.0").status_code == 201
    assert env.publish("@two/lib", "9.9.9").status_code == 201
    assert env.versions("@one/lib") == ["1.0.0"]


def test_foreign_images_are_ignored(env):
    """Someone pushes an ordinary image into the package's repository."""
    if env.mode == "token":
        pytest.skip("pushing directly needs a token: the other modes are enough")
    assert env.publish("@corp/mixed", "1.0.0").status_code == 201
    base = f"{env.registry_url}/v2/packages/npm-corp__mixed/manifests"
    headers = {"Authorization": f"Basic {encoded('writer')}"}
    manifest = httpx.get(f"{base}/1.0.0", headers=headers | {"Accept": MANIFEST}).json()
    manifest["config"]["mediaType"] = "application/vnd.oci.image.config.v1+json"
    pushed = httpx.put(f"{base}/2.0.0", headers=headers | {"Content-Type": MANIFEST}, json=manifest)
    assert pushed.status_code == 201
    assert env.versions("@corp/mixed") == ["1.0.0"]
