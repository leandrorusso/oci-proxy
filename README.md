<div align="center">

<img src="docs/assets/logo.svg" width="88" alt="">

# oci-proxy

**Your Docker registry is already a private package registry. It just doesn't know it yet.**

Publish and install private npm, Python and Maven packages,<br>
with the clients you already use and the registry you already run.

[Quick start](#quick-start) · [Pick your setup](#pick-your-setup) · [Documentation](docs/README.md) · [Contributing](CONTRIBUTING.md)

[![CI](https://github.com/leandrorusso/oci-proxy/actions/workflows/ci.yaml/badge.svg?branch=main)](https://github.com/leandrorusso/oci-proxy/actions/workflows/ci.yaml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

</div>

<img src="docs/assets/architecture.svg" alt="npm, Python, Maven and Gradle clients talk to oci-proxy. Private packages are stored in your Docker registry, public ones are redirected to npmjs, PyPI and Maven Central.">

> [!WARNING]
> **Early development, not ready for production.** Everything below is tested with real clients against `registry:3`, on every change. Docker Hub was tested by hand with a real account.

## Why oci-proxy

Private packages usually mean one more server: its own database, users, backups and bill. You already have a registry that does all of that for your images.

- **Nothing new to operate.** One stateless container. Packages, permissions and backups stay in your registry.
- **No plugins.** `npm publish`, `twine upload` and `mvn deploy` work as they are. So do installs.
- **The logins you already have.** Clients use their Docker registry user and password, and the registry decides who can read and write.
- **One address for everything.** Private packages come from your registry, public ones from npmjs, PyPI or Maven Central.
- **Safe from dependency confusion.** A name you declare private is never looked up in public, even when it is missing.
- **Releases that stay put.** A published version cannot be overwritten.

## Quick start

You need Docker. This starts oci-proxy together with a private registry on your machine:

```bash
git clone https://github.com/leandrorusso/oci-proxy.git && cd oci-proxy

# Create the user "alice"
mkdir -p auth
docker run --rm --entrypoint htpasswd httpd:2-alpine -Bbn alice 'a-password' > auth/htpasswd

docker compose up -d --build --wait
```

Now publish a first npm package:

```bash
mkdir hello && cd hello
export OCI_PROXY_AUTH=$(printf '%s' 'alice:a-password' | base64 | tr -d '\n')
cat > .npmrc <<'EOF'
@acme:registry=http://localhost:8080/npm/
//localhost:8080/npm/:_auth=${OCI_PROXY_AUTH}
EOF

npm init -y --scope=@acme
npm publish
npm view @acme/hello
```

That's it: `@acme/hello` now lives in your Docker registry.

## Pick your setup

Every setup is two short guides: one for the registry, one for the packages. Combine them freely.

**1. Where do packages live?**

| Registry | Status | Guide |
|---|---|---|
| Your own `registry:3` | Tested | [Self-hosted registry](docs/registries/self-hosted.md) |
| Docker Hub | Tested by hand, [with two gaps](docs/registries/docker-hub.md#what-has-been-tested) | [Docker Hub](docs/registries/docker-hub.md) |

**2. What do you publish?**

| Ecosystem | Clients tested | Guide |
|---|---|---|
| npm | npm, pnpm, yarn 1 | [npm](docs/ecosystems/npm.md) |
| Python | pip, uv, twine, poetry | [Python](docs/ecosystems/python.md) |
| Maven | Maven 3, Gradle 9 | [Maven and Gradle](docs/ecosystems/maven.md) |

For example, **npm + oci-proxy + Docker Hub** is [Docker Hub](docs/registries/docker-hub.md), then [npm](docs/ecosystems/npm.md). One instance serves all the ecosystems at once.

Going further: [configuration](docs/configuration.md) · [running in production](docs/deployment.md) · [how private names are protected](docs/security.md) · [design](docs/design.md)

## Contributing

Bug reports, ideas and pull requests are welcome: [CONTRIBUTING.md](CONTRIBUTING.md) explains how to start, and how to add an ecosystem. For vulnerabilities, see [SECURITY.md](SECURITY.md).

## License

[Apache-2.0](LICENSE). Product names and logos belong to their owners, who do not endorse this project. Icons from [Simple Icons](https://simpleicons.org).
