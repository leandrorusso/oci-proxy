# oci-proxy

Publish and install private packages using the Docker registry you already have.

> **Status:** early development, npm only, not ready for production. See [SPEC.md](SPEC.md) for the design and roadmap.

```bash
uv sync --extra dev

# Start the proxy on port 8080. Packages in the @acme scope are private, the others come from npmjs
OCI_REGISTRY=http://localhost:5000 OCI_NAMESPACE=packages NPM_PRIVATE='@acme/*' uv run oci-proxy
```

```ini
# .npmrc
registry=http://localhost:8080/npm/
//localhost:8080/npm/:_auth=${OCI_PROXY_AUTH}
```

`OCI_PROXY_AUTH` is the base64 of `user:password` for the Docker registry.

## Docker

`docker-compose.yaml` is an example that runs oci-proxy together with a registry. Create the first user, then start it:

```bash
mkdir -p auth
docker run --rm --entrypoint htpasswd httpd:2-alpine -Bbn alice 'a-password' > auth/htpasswd
docker compose up -d --build

npm login --auth-type=legacy --registry=http://localhost:8080/npm/
```

## Development

```bash
source .venv/bin/activate
ruff check . && ruff format --check . && mypy && lint-imports
pytest tests/unit

# REGISTRY_BIN is /bin/registry from the registry:3 image
REGISTRY_BIN=/path/to/registry pytest tests/e2e
```

pnpm and yarn are tested if installed. CI runs all of this on every push.
