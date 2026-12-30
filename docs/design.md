# Design

How oci-proxy works inside, and why. To use it, start from the [documentation](README.md).

- [Goals](#goals)
- [Architecture](#architecture)
- [How packages are stored](#how-packages-are-stored)
- [Requests](#requests): npm, Python, Maven
- [Security requirements](#security-requirements)
- [Docker Hub](#docker-hub)
- [Decisions](#decisions)

## Goals

- Work with standard clients, without plugins.
- Keep nothing: no database, no disk, no users. Backups, permissions and replication are those of the registry.
- Offer one address for private and public packages, without the risk of dependency confusion.
- Restart, or run several replicas, without losing data.
- Add an ecosystem by implementing one interface, without touching what exists.

Out of scope: copies of public packages, a web interface, search, user management, deleting packages from the client, npm packages without a scope.

## Architecture

```
oci_proxy/
  app.py                puts the pieces together
  core/                 knows OCI and HTTP, knows nothing about npm or Python
    config.py           settings from environment variables
    cache.py            in-memory cache
    errors.py           errors that become an HTTP response
    archive.py          safe reading of uploaded tarballs
    ecosystem.py        the interface every ecosystem implements, and the shared request flow
    registry/           OCI client: authentication, blobs, manifests, tags
    storage/            reads and writes packages, caching, private-repository guard
    http/               credentials, limits, error responses
  ecosystems/
    npm/  pypi/  maven/
```

### Dependency rule

```
app  ->  ecosystems  ->  core
```

`core` never imports from `ecosystems`, and an ecosystem never imports from another. import-linter checks both. Only `core/registry/` talks to the Docker registry.

### The ecosystem interface

An ecosystem is a class that extends [`Ecosystem`](../oci_proxy/core/ecosystem.py) and says how names, uploads and indexes work for one package manager. The request flow is written once, in the base class, so that no ecosystem can forget a security check:

| Handler | Steps, always in this order |
|---|---|
| `serve_listing` | normalize the name, redirect if public, list with the user's credentials, build the index |
| `serve_file` | normalize the name, redirect if public, find the tag, stream the file |
| `receive_upload` | refuse if public, check credentials, read the body within the limit, validate it, store it without overwriting |

An ecosystem can add handlers for features only it has, such as npm dist-tags.

### Replaceable libraries

Each library is imported in one place only, behind an interface of ours that shows none of its types. Replacing it means rewriting that place and nothing else. ruff rejects any other import.

| Library | Known only to | What the rest of the code uses |
|---|---|---|
| httpx | `core/registry/` | `Registry`, `Download`, `RegistryError` |
| cachetools | `core/cache.py` | `Cache` |
| pydantic-settings | `core/config.py` | `Settings`, `ConfigError` |
| semver | `ecosystems/npm/names.py` | `is_version` |
| packaging | `ecosystems/pypi/standards.py` | `Release`, `CoreMetadata`, `parse_filename` |
| python-multipart | `ecosystems/pypi/form.py` | `UploadForm` |
| defusedxml | `ecosystems/maven/pom.py` | `check_pom` |

FastAPI is the exception: it is the framework, and wrapping it would mean writing another one. Storage and the registry client do not know it.

## How packages are stored

**One published file = one OCI manifest = one tag.**

| | npm | Python | Maven |
|---|---|---|---|
| Package | `@acme/ui` | `acme-utils` | `com.acme:core` |
| Repository | `<ns>/npm_acme_ui` | `<ns>/pypi_acme-utils` | `<ns>/maven_com-acme_core_<hash>` |
| Files per version | 1 | many (wheels, sdist) | many (pom, jar, sources) |
| Tag | `1.2.0` | `1.2.0-<hash>` | `1.2.0-<hash>` |
| Aliases | dist-tags: `latest`, `beta` | none | none |

With one tag per file, two simultaneous uploads of different files cannot erase each other. An index per version, read and rewritten at every upload, would not give this guarantee.

### Names

A repository is `<ecosystem>_<group>_<name>`, or `<ecosystem>_<name>` where there are no groups. `_` only separates the parts, so two packages never share a repository. A single level below the namespace is all that Docker Hub allows.

Each part keeps lowercase letters, digits and single hyphens. If anything else is in the name, it becomes `-`, and the first 12 characters of the SHA-256 of the package name are added at the end: `com.acme:core` and `com-acme:core` stay apart.

In a tag, the hash is the one of the file name. OCI does not allow every character of a version: `+` becomes `-` and `!` becomes `_`, while the original version stays in the metadata.

### Manifest

```json
{
  "schemaVersion": 2,
  "mediaType": "application/vnd.oci.image.manifest.v1+json",
  "artifactType": "application/vnd.oci-proxy.npm.v1",
  "config": { "mediaType": "application/vnd.oci-proxy.npm.config.v1+json", "...": "metadata" },
  "layers": [ { "mediaType": "application/vnd.oci-proxy.file.v1", "...": "original file, byte for byte" } ],
  "annotations": {
    "org.opencontainers.image.created": "...",
    "org.opencontainers.image.title": "@acme/ui",
    "org.opencontainers.image.version": "1.2.0",
    "vnd.oci-proxy.tag": "1.2.0"
  }
}
```

`vnd.oci-proxy.tag` is the tag of the file: any other tag on the same manifest is an alias. Manifests not written by oci-proxy are ignored.

> [!IMPORTANT]
> Names, media types and annotations are how published packages are found. Changing them would lose existing packages.

## Requests

### npm

| Request | Behavior |
|---|---|
| `GET /npm/@scope/name` | Metadata of all versions |
| `GET /npm/@scope/name/-/name-1.0.0.tgz` | Tarball, streamed |
| `PUT /npm/@scope/name` | Publish; 409 if the version exists |
| `GET/PUT/DELETE /npm/-/package/<name>/dist-tags[/<tag>]` | Dist-tag management |
| `PUT /npm/-/user/org.couchdb.user:<user>` | `npm login --auth-type=legacy` |
| `GET /npm/-/whoami`, `/npm/-/ping` | Checks |
| `GET /npm/<non-private package>[/<version>]` | Redirect to npmjs |
| Unpublish, deprecate | 405 with an explanation |

On publish, oci-proxy verifies the SHA-512 and SHA-1 hashes, the name and version in the `package.json` inside the tarball, and that dist-tags point to the version being published. The first published version always receives `latest`.

### Python

| Request | Behavior |
|---|---|
| `GET /pypi/simple/<name>/` | File list, as HTML (PEP 503) and JSON (PEP 691) |
| `GET /pypi/files/<name>/<file>` | File, streamed |
| `GET /pypi/files/<name>/<file>.metadata` | Metadata of a wheel (PEP 658), to resolve dependencies without downloading it |
| `POST /pypi/legacy/` | Upload; 409 if the file exists |
| `GET /pypi/simple/<non-private>/` | Redirect to PyPI |

On publish, oci-proxy verifies the SHA-256, that the file name is a valid wheel or sdist, and that the name and version match the ones in the form and in the metadata inside.

`PYPI_PRIVATE` uses normalized names. A pattern with `_`, `.` or `--` would match nothing and send private names to PyPI, so it stops the startup.

### Maven

Paths follow the standard repository layout, used by both Maven and Gradle.

| Request | Behavior |
|---|---|
| `GET /maven/<group>/<artifact>/<version>/<file>` | File, streamed |
| `GET <file>.md5`, `.sha1`, `.sha256`, `.sha512` | Computed when the file was published |
| `GET /maven/<group>/<artifact>/maven-metadata.xml` | Built from the stored files, oldest version first |
| `PUT <file>` | Publish; 409 if the file exists |
| `PUT <file>.<checksum>` | Compared with the stored file, not stored; 400 if different |
| `PUT .../maven-metadata.xml` | Accepted and dropped, because we build it |
| `GET` for a non-private package | Redirect to Maven Central |

On publish, oci-proxy verifies that the file name follows the layout, and that a POM declares the coordinates of its path, directly or through its parent. Other files are opaque.

`latest` and `release` are the last version published. Clients order the versions themselves when they resolve a range.

A `MAVEN_PRIVATE` pattern without `:` would match nothing, so it stops the startup. Paths that do not name a package, such as the metadata of a whole group, return 404 if they may belong to a private one: they are never redirected.

Files are published one at a time. If a deploy stops half way, publishing the same version again fails with 409.

## Security requirements

1. Private names are looked up only in the registry, never in public. Redirects never carry credentials.
2. Cached data is served only after the registry has accepted that user's credentials for that repository.
3. Credentials never appear in logs, and are never sent to hosts other than the registry and its token service. With an HTTPS registry, the token service must be HTTPS.
4. A published version cannot be overwritten.
5. Request size and decompressed size are limited, and credentials are verified before reading the body of an upload.
6. A warning is logged at startup if the registry needs no authentication.
7. The container runs without root and with a read-only filesystem.

**Known limitation:** two replicas that receive the same version at the same instant can overwrite each other, because OCI has no conditional write. Immutable tags on the registry, where available, or a single replica avoid this.

## Docker Hub

- `docker.io` is translated to `registry-1.docker.io`; the namespace is the user or the organization.
- A repository created by a push may be public, depending on the settings of the account. So, only there and by default, publishing to a public repository is refused (`REQUIRE_PRIVATE`), and so is creating a repository (`ALLOW_CREATE`).
- An empty repository answers like a missing one, so `ALLOW_CREATE` is needed for its first publish too.
- Manifest reads count towards pull limits: oci-proxy uses `HEAD` requests, and caches by digest.

## Decisions

**Public packages are redirected, not copied.** It keeps oci-proxy small and the registry clean. To be reconsidered if offline work is needed.

**One registry per instance.** It is set by the administrator. If clients could choose it, they could send other people's credentials elsewhere.

**Our own OCI client.** Libraries come first, and this is the only exception. Tested in December 2026 against `registry:3`: with oras-py 0.2.44, deleting an alias deletes the version, pushing fails with token authentication, and `get_manifest` uses the server's own `docker login` instead of the user's credentials. python-dxf 12.1.1 refuses to authenticate over HTTP, which excludes registries on an internal network.

**`_` between the parts of a name.** The Docker Hub website refuses `__`, and its documentation does not allow `.`. A `-` would be ambiguous: `@acme/ui-kit` and `@acme-ui/kit`.

**No Maven SNAPSHOT versions.** They change after being published, and files here never do.
