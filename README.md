# oci-proxy

Publish and install private packages using the Docker registry you already have.

> **Status:** early development, npm only, not ready for production. See [SPEC.md](SPEC.md) for the design and roadmap.

```bash
pip install -e '.[dev]'

# Start the proxy on port 8080. Packages in the @acme scope are private, the others come from npmjs
OCI_REGISTRY=http://localhost:5000 OCI_NAMESPACE=packages NPM_PRIVATE='@acme/*' python -m oci_proxy
```

```ini
# .npmrc
registry=http://localhost:8080/npm/
//localhost:8080/npm/:_auth=${OCI_PROXY_AUTH}
```

`OCI_PROXY_AUTH` is the base64 of `user:password` for the Docker registry.

## Development

```bash
ruff check . && ruff format --check . && mypy && lint-imports
pytest tests/unit

# REGISTRY_BIN is /bin/registry from the registry:3 image
REGISTRY_BIN=/path/to/registry pytest tests/e2e
```

pnpm and yarn are tested if installed.
