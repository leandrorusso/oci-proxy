"""Builds npm packages, and runs real npm clients."""

import base64
import hashlib
import io
import json
import os
import subprocess
import tarfile

from tests.support.users import encoded


def tarball(name, version, code="module.exports = 1", **package):
    """Build a package like `npm pack` does."""
    files = {
        "package/package.json": json.dumps({"name": name, "version": version} | package),
        "package/index.js": code,
    }
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as archive:
        for path, text in files.items():
            info = tarfile.TarInfo(path)
            info.size = len(text)
            archive.addfile(info, io.BytesIO(text.encode()))
    return out.getvalue()


def publish_body(name, version, content=None, tag="latest"):
    """Build the document that `npm publish` sends."""
    content = tarball(name, version) if content is None else content
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(content).digest()).decode()
    metadata = {"name": name, "version": version, "dist": {"integrity": integrity}}
    return {
        "name": name,
        "dist-tags": {tag: version},
        "versions": {version: metadata},
        "_attachments": {f"{name}-{version}.tgz": {"data": base64.b64encode(content).decode()}},
    }


class NpmClient:
    """Runs npm, pnpm or yarn as a user, isolated from the machine's configuration."""

    def __init__(self, proxy_url, tmp, user="writer", tool="npm"):
        self.tmp, self.tool = tmp, tool
        host = proxy_url.removeprefix("http:")
        self.npmrc = f"registry={proxy_url}/npm/\n{host}/npm/:_auth={encoded(user)}\n"

    def project(self, folder, **package):
        path = self.tmp / folder
        path.mkdir()
        (path / "package.json").write_text(json.dumps(package))
        (path / ".npmrc").write_text(self.npmrc)
        (path / "index.js").write_text("module.exports = 1")
        return path

    def run(self, cwd, *args, cache="cache", check=True):
        # Installs need their own cache, or npm silently reuses what publish left there.
        cache = str(self.tmp / cache)
        env = {k: v for k, v in os.environ.items() if not k.lower().startswith("npm_config_")}
        env |= {
            "npm_config_cache": cache,
            "npm_config_store_dir": cache,
            "npm_config_userconfig": str(self.tmp / "none"),
            "npm_config_update_notifier": "false",
            "XDG_DATA_HOME": cache,
            "XDG_CACHE_HOME": cache,
        }
        result = subprocess.run(
            [self.tool, *args], cwd=cwd, env=env, capture_output=True, text=True
        )
        assert not check or result.returncode == 0, result.stdout + result.stderr
        return result
