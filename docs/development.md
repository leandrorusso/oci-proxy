# Development

```bash
uv sync --extra dev
source .venv/bin/activate

ruff check . && ruff format --check . && mypy && lint-imports
pytest tests/unit

# Real clients against a real registry. REGISTRY_BIN is /bin/registry from the registry:3 image
REGISTRY_BIN=/path/to/registry pytest tests/e2e
```

pnpm, yarn, Maven and Gradle are tested if installed. CI runs all of this on every push.

To run oci-proxy without Docker:

```bash
OCI_REGISTRY=http://localhost:5000 OCI_NAMESPACE=packages NPM_PRIVATE='@acme/*' oci-proxy
```

To add an ecosystem, implement one interface: see the [checklist](../SPEC.md#checklist-for-a-new-ecosystem). The [specification](../SPEC.md) also holds the code guidelines.
