"""The real clients, with one index address for private and public packages."""

import os
import shutil
import subprocess

import pytest

from tests.support.pypi import upload_form, wheel, wheel_name
from tests.support.users import PASSWORDS

pytestmark = pytest.mark.skipif(not shutil.which("uv"), reason="uv not installed")


class Client:
    """Runs commands with an empty package cache and no configuration of the machine."""

    def __init__(self, env, tmp):
        self.tmp = tmp
        host = env.url.removeprefix("http://")
        self.index = f"http://writer:{PASSWORDS['writer']}@{host}/pypi/simple/"
        self.upload_url = f"{env.url}/pypi/legacy/"

    def run(self, *command, cwd=None, **env):
        ours = ("PIP_", "UV_", "TWINE_", "POETRY_", "VIRTUAL_ENV", "PYTHONDONTWRITEBYTECODE")
        base = {key: value for key, value in os.environ.items() if not key.startswith(ours)}
        result = subprocess.run(
            command, cwd=cwd or self.tmp, env=base | env, capture_output=True, text=True
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    def venv(self):
        self.run("uv", "venv", "--seed", "--python", "3.12", "venv")
        return str(self.tmp / "venv/bin/python")


@pytest.fixture
def client(env, tmp_path):
    return Client(env, tmp_path)


def build(client, name):
    """Build a wheel and an sdist that depend on a public package."""
    project = client.tmp / name
    package = project / "src" / name.replace("-", "_")
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("import idna\nvalue = 42\n")
    (project / "pyproject.toml").write_text(
        f'[project]\nname = "{name}"\nversion = "1.0"\n'
        'requires-python = ">=3.8"\ndependencies = ["idna==3.10"]\n'
        '[build-system]\nrequires = ["hatchling"]\nbuild-backend = "hatchling.build"\n'
    )
    client.run("uv", "build", cwd=project)
    return sorted(str(path) for path in (project / "dist").glob("*-1.0*"))


def check(client, python, name):
    module = name.replace("-", "_")
    code = f"import {module}, idna; print({module}.value, idna.__version__)"
    assert client.run(python, "-c", code).split() == ["42", "3.10"]


def test_twine_and_pip(client):
    name = "corp-twine"
    credentials = {"TWINE_USERNAME": "writer", "TWINE_PASSWORD": PASSWORDS["writer"]}
    command = ["uvx", "twine", "upload", "--non-interactive", "--repository-url", client.upload_url]
    client.run(*command, *build(client, name), **credentials)

    python = client.venv()
    install = ["-m", "pip", "install", "--no-cache-dir", "--index-url", client.index]
    output = client.run(python, *install, name)
    # The dependencies are read before downloading the wheel.
    assert ".whl.metadata" in output
    check(client, python, name)

    # The sdist works too.
    client.run(python, "-m", "pip", "uninstall", "--yes", name)
    client.run(python, *install, "--no-binary", name, name)
    check(client, python, name)


def test_uv(client):
    name = "corp-uv"
    credentials = {"UV_PUBLISH_USERNAME": "writer", "UV_PUBLISH_PASSWORD": PASSWORDS["writer"]}
    publish = ["uv", "publish", "--publish-url", client.upload_url]
    client.run(*publish, *build(client, name), **credentials)
    python = client.venv()
    client.run(
        *["uv", "pip", "install", "--no-cache", "--python", python],
        *["--default-index", client.index, name],
    )
    check(client, python, name)


def test_poetry(env, client):
    name = "corp-poetry"
    credentials = {"TWINE_USERNAME": "writer", "TWINE_PASSWORD": PASSWORDS["writer"]}
    command = ["uvx", "twine", "upload", "--non-interactive", "--repository-url", client.upload_url]
    client.run(*command, *build(client, name), **credentials)

    app = client.tmp / "app"
    app.mkdir()
    (app / "pyproject.toml").write_text(
        '[project]\nname = "app"\nversion = "1.0"\nrequires-python = ">=3.12,<4"\n'
        f'dependencies = ["{name}"]\n[tool.poetry]\npackage-mode = false\n'
        f'[[tool.poetry.source]]\nname = "ours"\nurl = "{env.url}/pypi/simple/"\n'
    )
    settings = {
        "POETRY_HTTP_BASIC_OURS_USERNAME": "writer",
        "POETRY_HTTP_BASIC_OURS_PASSWORD": PASSWORDS["writer"],
        "POETRY_CACHE_DIR": str(client.tmp / "poetry-cache"),
        "POETRY_VIRTUALENVS_IN_PROJECT": "true",
        "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring",
    }
    client.run("uvx", "--python", "3.12", "poetry", "install", cwd=app, **settings)
    check(client, str(app / ".venv/bin/python"), name)


def test_incompatible_versions_are_skipped(env, client):
    name = "corp-requires"
    for version, requires in (("1.0", ">=3.8"), ("2.0", ">=99")):
        content = wheel(name, version, requires_python=requires)
        form = upload_form(name, version, wheel_name(name, version), content)
        assert env.request("POST", "/pypi/legacy/", **form).status_code == 201
    python = client.venv()
    pip = [python, "-m", "pip", "--disable-pip-version-check"]
    client.run(*pip, "install", "--no-cache-dir", "--index-url", client.index, name)
    assert "Version: 1.0" in client.run(*pip, "show", name)
