# Deployment

## TLS

oci-proxy speaks plain HTTP, and clients send passwords. Outside your own machine, always put a reverse proxy with TLS in front, and set `PUBLIC_URL` to the address clients use:

```bash
PUBLIC_URL=https://packages.example.com
```

For example, a complete `Caddyfile`:

```
packages.example.com {
    reverse_proxy oci-proxy:8080
}
```

The reverse proxy must accept uploads as large as `MAX_BODY_MB`. nginx stops at 1 MB unless you raise `client_max_body_size`.

## Container

The image runs without root and works with a read-only filesystem, as in [`docker-compose.yaml`](../docker-compose.yaml). It has no volumes. `GET /health` tells whether the process is up; it does not check the registry.

An upload is held in memory while it is published, so leave room for `MAX_BODY_MB` times the uploads you expect at the same moment. Downloads are streamed.

## Replicas

You can run several: they share nothing but the registry. There is one risk: if two replicas receive the *same version* at the *same instant*, one can overwrite the other. Use immutable tags if your registry has them, or a single replica.

## Backups and deletion

Back up the registry, and you have backed up the packages. To delete a version, delete its tags from the registry.
