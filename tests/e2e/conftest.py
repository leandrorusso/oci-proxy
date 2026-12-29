"""Runs oci-proxy against a real `registry:3`, in the three authentication modes it supports.

Set REGISTRY_BIN to the registry binary, which is /bin/registry in the image.
"""

import json
import os
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path

import bcrypt
import httpx
import pytest

from tests.support.npm import publish_body
from tests.support.processes import running, running_proxy
from tests.support.token_server import running_token_server
from tests.support.users import PASSWORDS, encoded


@dataclass
class Env:
    mode: str
    url: str
    registry_url: str
    tmp: Path

    def request(self, method, path, user="writer", base=None, **options):
        headers = {"Authorization": f"Basic {encoded(user)}"} if user else {}
        url = (base or self.url) + path
        return httpx.request(method, url, headers=headers, timeout=30, **options)

    def publish(self, name, version, user="writer", base=None, **options):
        body = publish_body(name, version, **options)
        path = "/npm/" + name.replace("/", "%2f")
        return self.request("PUT", path, user, base, json=body)

    def versions(self, name, user="writer"):
        return list(self.request("GET", f"/npm/{name}", user).json()["versions"])


@pytest.fixture(scope="session", params=["open", "htpasswd", "token"])
def env(request, tmp_path_factory):
    binary = os.environ.get("REGISTRY_BIN")
    if not binary:
        pytest.skip("REGISTRY_BIN is not set")
    mode, tmp = request.param, tmp_path_factory.mktemp(request.param)

    with _auth(mode, tmp) as auth:
        config = {
            "version": "0.1",
            "storage": {
                "filesystem": {"rootdirectory": str(tmp / "data")},
                "delete": {"enabled": True},
            },
            "http": {"addr": "127.0.0.1:0"},
        } | ({"auth": auth} if auth else {})
        (tmp / "config.yml").write_text(json.dumps(config))  # JSON is valid YAML.

        command = [binary, "serve", str(tmp / "config.yml")]
        with running(command, tmp / "registry.log") as url, running_proxy(tmp, url) as proxy:
            yield Env(mode, proxy, url, tmp)


def _auth(mode, tmp):
    if mode == "token":
        return running_token_server(tmp)
    if mode == "htpasswd":
        users = [
            f"{user}:{bcrypt.hashpw(password.encode(), bcrypt.gensalt(4)).decode()}"
            for user, password in PASSWORDS.items()
        ]
        (tmp / "htpasswd").write_text("\n".join(users))
        return nullcontext({"htpasswd": {"realm": "test", "path": str(tmp / "htpasswd")}})
    return nullcontext(None)
