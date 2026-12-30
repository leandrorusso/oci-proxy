# oci-proxy

Publish and install private npm, Python and Maven packages using the Docker registry you already have.

> **Status:** early development, not ready for production. See [SPEC.md](SPEC.md) for the design and roadmap.

```bash
uv sync --extra dev

# Start the proxy on port 8080. These names are private, all others come from the public registries
OCI_REGISTRY=http://localhost:5000 OCI_NAMESPACE=packages \
  NPM_PRIVATE='@acme/*' PYPI_PRIVATE='acme-*' MAVEN_PRIVATE='com.acme:*,com.acme.*:*' \
  uv run oci-proxy
```

## Clients

Clients use the user name and password of the Docker registry.

```ini
# .npmrc
registry=http://localhost:8080/npm/
//localhost:8080/npm/:_auth=${OCI_PROXY_AUTH}
```

`OCI_PROXY_AUTH` is the base64 of `user:password`.

```bash
twine upload --repository-url http://localhost:8080/pypi/legacy/ dist/*
uv publish --publish-url http://localhost:8080/pypi/legacy/

pip install --index-url http://USER:PASSWORD@localhost:8080/pypi/simple/ acme-utils
uv pip install --default-index http://USER:PASSWORD@localhost:8080/pypi/simple/ acme-utils
```

Never use `--extra-index-url`: pip would mix the two indexes, and an outsider could replace a private package by publishing its name on PyPI.

For Maven, in `~/.m2/settings.xml`:

```xml
<settings>
  <servers>
    <server><id>oci-proxy</id><username>USER</username><password>PASSWORD</password></server>
  </servers>
  <mirrors>
    <mirror><id>oci-proxy</id><mirrorOf>*</mirrorOf><url>http://localhost:8080/maven/</url></mirror>
  </mirrors>
</settings>
```

To publish, use the same `id` and address in the `distributionManagement` of the project. Gradle uses `http://localhost:8080/maven/` as a `maven` repository, both to resolve and to publish. SNAPSHOT versions are not supported.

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

pnpm, yarn, Maven and Gradle are tested if installed. CI runs all of this on every push.
