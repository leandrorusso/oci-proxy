# Configuration

oci-proxy reads environment variables, once, at startup. Only the first two are required.

| Variable | Default | Meaning |
|---|---|---|
| `OCI_REGISTRY` | | Address of the registry: `https://registry.example.com`, `docker.io` |
| `OCI_NAMESPACE` | | Where packages are stored: `packages`, or your Docker Hub user |
| `NPM_PRIVATE` | empty | Private npm names: `@acme/*` |
| `PYPI_PRIVATE` | empty | Private Python names: `acme-*,internal-tool` |
| `MAVEN_PRIVATE` | empty | Private Maven names: `com.acme:*,com.acme.*:*` |
| `PUBLIC_URL` | from the request | Address that clients use. Set it in production |
| `PUBLIC_REDIRECT` | `true` | If `false`, public packages answer 404 instead of redirecting |
| `REQUIRE_PRIVATE` | `true` only on Docker Hub | Refuse to publish to a repository that anyone can read |
| `ALLOW_CREATE` | `false` only on Docker Hub | Allow the first publish of a package to create its repository |
| `MAX_BODY_MB` | `100` | Largest upload |
| `HOST`, `PORT` | `0.0.0.0`, `8080` | Where the server listens |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Reverse proxies whose `X-Forwarded-*` headers are trusted |

An ecosystem without private names refuses uploads and only redirects.

There is no variable for credentials: each client sends its own. One instance serves one registry.
