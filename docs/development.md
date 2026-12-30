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

## Releasing

1. Set the version in `pyproject.toml` and `oci_proxy/__init__.py`, run `uv lock`, and merge to `main`.
2. Tag that commit and push the tag:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The [release workflow](../.github/workflows/release.yaml) runs all the checks again, then builds, publishes and signs the image. After the first release, make the package public once, in its settings on GitHub.
