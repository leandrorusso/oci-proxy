# Contributing

Thank you for helping! Bug reports, questions and pull requests are all welcome.

- **Found a bug?** Open an issue with the client and registry you use, what you ran, and what happened. Remove passwords and tokens from what you paste.
- **Want a new feature?** Open an issue first, so we can agree on it before you write the code.
- **Found a vulnerability?** Do not open an issue: see [SECURITY.md](SECURITY.md).

## Pull requests

1. Fork the repository and create a branch.
2. Make one change per pull request, with a test that fails without it.
3. Run the checks below.
4. Open the pull request, and say what changes for the user and why.

`main` only changes through pull requests, and CI must pass. By contributing you agree that your work is released under the [Apache-2.0 license](LICENSE).

## Setup

You need [uv](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev
source .venv/bin/activate

ruff check . && ruff format --check . && mypy && lint-imports
pytest tests/unit
```

The end-to-end tests run real clients against a real registry, whose program comes from its image:

```bash
docker cp "$(docker create registry:3)":/bin/registry /tmp/registry
REGISTRY_BIN=/tmp/registry pytest tests/e2e
```

They need npm. pnpm, yarn, Maven and Gradle are skipped if they are not installed: CI runs them all.

To try your changes, start oci-proxy without Docker:

```bash
OCI_REGISTRY=http://localhost:5000 OCI_NAMESPACE=packages NPM_PRIVATE='@acme/*' oci-proxy
```

## Code

The code is written for the person who will read it next.

- The plain solution wins over the clever one. No code for future needs.
- Libraries come first, each imported in one place only: see [Replaceable libraries](docs/design.md#replaceable-libraries).
- One module, one responsibility, with a docstring that says what it is for.
- Comments explain why, not what.
- Type hints everywhere, and everything in English.

## Adding an ecosystem

1. Create `oci_proxy/ecosystems/<name>/` with a class that implements [`Ecosystem`](oci_proxy/core/ecosystem.py). Python is a good example to follow.
2. Add it to the list in `oci_proxy/ecosystems/__init__.py`.
3. Describe its requests in `tests/support/ecosystems.py`, so that the shared contract tests run against it, and add tests with its real clients.
4. Write its guide in `docs/ecosystems/`, and link it from `README.md`.

It should not need changes to `core/` or to other ecosystems. If it does, explain why in a separate pull request.

## Releasing

For maintainers.

1. Set the version in `pyproject.toml` and `oci_proxy/__init__.py`, run `uv lock`, and update `CHANGELOG.md`.
2. After merging, tag that commit on `main`: `git tag v0.2.0 && git push origin v0.2.0`.

The [release workflow](.github/workflows/release.yaml) runs all the checks again, then builds, publishes and signs the image.
