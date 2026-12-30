# Documentation

Setting up oci-proxy takes two steps. Each guide stands on its own.

1. **Connect a registry:** [self-hosted](registries/self-hosted.md) or [Docker Hub](registries/docker-hub.md)
2. **Configure your clients:** [npm](ecosystems/npm.md), [Python](ecosystems/python.md), [Maven and Gradle](ecosystems/maven.md)

Reference:

- [Configuration](configuration.md): every environment variable
- [Deployment](deployment.md): TLS, limits, replicas
- [Security](security.md): private names, credentials, immutable releases
- [Design](design.md): architecture, storage format, decisions
- [Contributing](../CONTRIBUTING.md): running the checks, adding an ecosystem

The guides use `http://localhost:8080` as the address of oci-proxy, `alice` as the user and `acme` as your organization. Replace them with yours.
