# Self-hosted registry

Step 1 of 2. Store packages in a Docker registry that you run.

## Start from scratch

[`docker-compose.yaml`](../../docker-compose.yaml) runs oci-proxy together with a `registry:3`. Create the first user, then start it:

```bash
mkdir -p auth
docker run --rm --entrypoint htpasswd httpd:2-alpine -Bbn alice 'a-password' > auth/htpasswd
docker compose up -d --wait
```

The example uses the `latest` image. To update it, run `docker compose pull`, then `docker compose up -d` again.

To add users, append more lines to `auth/htpasswd` with `>>`. With `htpasswd`, every user can read and publish everything: for finer permissions the registry needs a token service.

## Use the registry you already have

```bash
docker run -d --name oci-proxy -p 127.0.0.1:8080:8080 \
  -e OCI_REGISTRY=https://registry.example.com \
  -e OCI_NAMESPACE=packages \
  -e NPM_PRIVATE='@acme/*' \
  -e PYPI_PRIVATE='acme-*' \
  -e MAVEN_PRIVATE='com.acme:*,com.acme.*:*' \
  ghcr.io/leandrorusso/oci-proxy:0.1
```

Set only the `*_PRIVATE` variables of the ecosystems you use. They list the names that belong to you: see [Security](../security.md).

Packages appear next to your images, under the namespace: `packages/npm_acme_ui`, `packages/pypi_acme-utils`, `packages/maven_com-acme_core_0c3e71c57287`.

Good to know:

- `localhost` inside the container is the container itself. Use an address that the container can reach.
- Removing npm dist-tags needs `REGISTRY_STORAGE_DELETE_ENABLED=true` on the registry.
- Registries with Basic or token authentication work. Harbor, GHCR and others speak the same protocol but have not been tested.

## Registries without authentication

They work, and installing needs no credentials. To publish, npm, uv and twine insist on having some, even if the registry ignores them: use any user and password, such as `any` and `any`, where the guides say `alice`.

> [!WARNING]
> Whoever can reach oci-proxy can then publish and read every package. Keep both oci-proxy and the registry on a network you trust. oci-proxy logs a warning at startup.

## Check that it works

```bash
curl http://localhost:8080/health
docker logs oci-proxy   # or: docker compose logs oci-proxy
```

The log lists your private names.

**Next, step 2:** [npm](../ecosystems/npm.md) · [Python](../ecosystems/python.md) · [Maven and Gradle](../ecosystems/maven.md)
