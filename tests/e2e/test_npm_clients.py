"""The real clients, with one registry address for private and public packages."""

import json
import shutil
import subprocess

import pytest

from tests.support.ecosystems import ALL
from tests.support.npm import NpmClient


def test_publish_and_install(env, tmp_path):
    npm = NpmClient(env.url, tmp_path)
    lib = npm.project("lib", name="@corp/lib", version="1.9.0", dependencies={"ms": "2.1.3"})
    npm.run(lib, "publish")
    npm.run(lib, "version", "1.10.0", "--no-git-tag-version")
    npm.run(lib, "publish")
    npm.run(lib, "version", "2.0.0-beta.1", "--no-git-tag-version")
    npm.run(lib, "publish", "--tag", "beta")
    assert npm.run(lib, "publish", "--tag", "beta", check=False).returncode != 0

    view = json.loads(npm.run(lib, "view", "@corp/lib", "--json").stdout)
    assert view["versions"] == ["1.9.0", "1.10.0", "2.0.0-beta.1"]
    assert view["dist-tags"] == {"latest": "1.10.0", "beta": "2.0.0-beta.1"}

    # The private package comes from here, its public dependency from npmjs.
    app = npm.project("app", name="app", version="1.0.0")
    npm.run(app, "install", "@corp/lib@^1.9.0", cache="clean-1")
    script = "[require('@corp/lib/package.json').version, require('ms')('1m')].join()"
    shown = subprocess.run(["node", "-p", script], cwd=app, capture_output=True, text=True)
    assert shown.stdout.strip() == "1.10.0,60000"
    lock = json.loads((app / "package-lock.json").read_text())["packages"]
    assert lock["node_modules/@corp/lib"]["resolved"].startswith(f"{env.url}/npm/")
    assert lock["node_modules/ms"]["resolved"].startswith("https://registry.npmjs.org/")

    shutil.rmtree(app / "node_modules")
    npm.run(app, "ci", cache="clean-2")
    assert (app / "node_modules/@corp/lib/index.js").exists()


def test_dist_tags_and_unpublish(env, tmp_path):
    npm = NpmClient(env.url, tmp_path)
    lib = npm.project("lib", name="@corp/tags", version="1.0.0")
    npm.run(lib, "publish", "--tag", "beta")
    npm.run(lib, "dist-tag", "add", "@corp/tags@1.0.0", "stable")
    npm.run(lib, "dist-tag", "rm", "@corp/tags", "beta")
    listed = npm.run(lib, "dist-tag", "ls", "@corp/tags").stdout
    assert "stable: 1.0.0" in listed and "latest: 1.0.0" in listed and "beta" not in listed

    # Removing the alias must not remove the version.
    refused = npm.run(lib, "unpublish", "@corp/tags@1.0.0", "--force", check=False)
    assert refused.returncode != 0
    assert npm.run(lib, "deprecate", "@corp/tags", "old", check=False).returncode != 0
    assert ALL["npm"].versions(env, "tags") == ["1.0.0"]


@pytest.mark.parametrize("tool", ["pnpm", "yarn"])
def test_other_clients_install(env, tmp_path, tool):
    if not shutil.which(tool):
        pytest.skip(f"{tool} not installed")
    assert env.publish(f"@corp/for-{tool}", "1.0.0").status_code == 201
    client = NpmClient(env.url, tmp_path, tool=tool)
    client.npmrc += "always-auth=true\n"
    app = client.project("app", name="app", version="1.0.0")
    client.run(app, "add", f"@corp/for-{tool}", "ms@2.1.3")
    assert (app / f"node_modules/@corp/for-{tool}/index.js").exists()
    assert (app / "node_modules/ms/index.js").exists()
