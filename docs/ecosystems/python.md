# Python

Step 2 of 2. You need a running oci-proxy: [self-hosted registry](../registries/self-hosted.md) or [Docker Hub](../registries/docker-hub.md).

## On oci-proxy

Declare your packages as private:

```bash
PYPI_PRIVATE='acme-*,internal-tool'
```

Write names in lowercase with single hyphens. `acme-*` also covers `Acme_Utils`, because Python treats them as the same name.

> [!CAUTION]
> Always make oci-proxy the **only** index. With `--extra-index-url`, pip mixes it with PyPI, and an outsider could replace your package by publishing its name there. Public packages still work: oci-proxy redirects them to PyPI.

The user and password (or token) are those of your Docker registry. In a URL, special characters must be percent-encoded: `@` becomes `%40`.

## pip

```bash
export PIP_INDEX_URL='http://alice:a-password@localhost:8080/pypi/simple/'
pip install acme-utils
```

pip refuses plain HTTP on hosts other than `localhost`: use [TLS](../deployment.md).

## uv

In `pyproject.toml`:

```toml
[[tool.uv.index]]
name = "oci-proxy"
url = "http://localhost:8080/pypi/simple/"
default = true
```

```bash
export UV_INDEX_OCI_PROXY_USERNAME=alice
export UV_INDEX_OCI_PROXY_PASSWORD='a-password'
uv add acme-utils
```

To publish:

```bash
export UV_PUBLISH_USERNAME=alice
export UV_PUBLISH_PASSWORD='a-password'
uv build
uv publish --publish-url http://localhost:8080/pypi/legacy/
```

## twine

```bash
export TWINE_USERNAME=alice
export TWINE_PASSWORD='a-password'
twine upload --repository-url http://localhost:8080/pypi/legacy/ dist/*
```

## Poetry

In `pyproject.toml`:

```toml
[[tool.poetry.source]]
name = "ociproxy"
url = "http://localhost:8080/pypi/simple/"
```

```bash
export POETRY_HTTP_BASIC_OCIPROXY_USERNAME=alice
export POETRY_HTTP_BASIC_OCIPROXY_PASSWORD='a-password'
poetry add acme-utils
```

To publish:

```bash
export POETRY_REPOSITORIES_OCIPROXY_URL=http://localhost:8080/pypi/legacy/
poetry publish --build --repository ociproxy
```

## Limits

- Yanking and `.zip` source distributions are not supported.
- A published file cannot be replaced, not even with the same version.

## If something goes wrong

| Answer | Reason |
|---|---|
| `Configuration error: ... PYPI_PRIVATE` at startup | The pattern uses `_`, `.` or `--`: write it with single hyphens |
| `401` | The user or password is missing or wrong |
| `403` on upload | The name does not match `PYPI_PRIVATE` |
| `404` on a private package | It was never published, or you cannot read it |
| `409` | That file is already published: raise the version |
