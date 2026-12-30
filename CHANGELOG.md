# Changelog

Versions follow [semantic versioning](https://semver.org). Before 1.0, a minor version may contain breaking changes.

## 0.1.0 - 2026-12-30

First release.

- Publish and install private packages with npm, pnpm, yarn, pip, uv, twine, poetry, Maven and Gradle.
- Store them in `registry:3` or Docker Hub, with the users and permissions of the registry.
- Redirect public packages to npmjs, PyPI and Maven Central. Private names are never looked up there.
- Docker image for Intel and ARM.
