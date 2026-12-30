# oci-proxy: specification

Status: draft 2, 29 December 2026.

Name: `oci-proxy` for the repository, the package and the Docker image; `oci_proxy` for the Python module, which cannot contain a hyphen.

## 1. What it does

oci-proxy lets teams publish and install **npm**, **Python** and **Maven** packages using a Docker registry they already run as the only storage.

```
npm publish / twine upload  ->  oci-proxy  ->  Docker registry
npm install / pip install   <-  oci-proxy  <-  Docker registry   (private packages)
                                    └── redirect to npmjs / PyPI (public packages)
```

The service has no database, no disk and no users of its own. Backups, permissions and replication are those of the registry.

### Goals
- Work with standard clients, without plugins: npm, pnpm, yarn, pip, uv, twine, poetry.
- Work with `registry:3` and with Docker Hub.
- Offer a single address for private and public packages, without the risk of dependency confusion.
- Restart or run several replicas without losing data.
- **Adding an ecosystem means implementing one interface, without reworking what exists** (§3).

### Out of scope for v1
- Keeping copies of public packages (D2, §14).
- Web interface, search, user management.
- Deleting packages from the client: this is done on the registry.
- Private npm packages without a scope.

## 2. Architecture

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
    storage/            reads and writes artifacts, caching, private-repository guard
    http/               credentials, limits, error responses
  ecosystems/
    __init__.py         the list of available ecosystems
    npm/                everything about npm
      routes/           the URLs, grouped by topic
    pypi/               everything about Python
    maven/              everything about Maven and Gradle
tests/
  unit/                 no network
  e2e/                  real clients and a real registry
  support/              servers and builders used by the tests
```

### Dependency rule

```
app  ->  ecosystems  ->  core
```

- `core` never imports from `ecosystems`.
- An ecosystem never imports from another ecosystem.
- Only `core/registry/` talks to the Docker registry.

import-linter checks the first two, so they cannot erode over time.

### Replaceable libraries

Each library is imported in one place only, behind an interface of ours that shows none of its types. Replacing it means rewriting that place and nothing else.

| Library | Known only to | What the rest of the code uses |
|---|---|---|
| httpx | `core/registry/` | `Registry`, `Download`, `RegistryError` |
| cachetools | `core/cache.py` | `Cache` |
| pydantic-settings | `core/config.py` | `Settings`, `ConfigError` |
| semver | `ecosystems/npm/names.py` | `is_version` |
| packaging | `ecosystems/pypi/standards.py` | `Release`, `CoreMetadata`, `parse_filename` |
| python-multipart | `ecosystems/pypi/form.py` | `UploadForm` |
| defusedxml | `ecosystems/maven/pom.py` | `check_pom` |

ruff rejects any other import. FastAPI is the exception: it is the framework, and wrapping it would mean writing another one. It stays in `app.py`, `core/ecosystem.py`, `core/http/`, and the ecosystems; storage and the registry client do not know it.

### Patterns in use

| Pattern | Where | What it gives us |
|---|---|---|
| Ports and adapters | `Ecosystem` is the port, npm and Python are adapters | The core does not change when an ecosystem is added |
| Template method | `Ecosystem` runs the request flow, subclasses fill in the steps | Security checks are written once and cannot be forgotten |
| Plugin registry | `ecosystems/__init__.py` | Adding an ecosystem is one line |
| Dependency injection | The store is passed to the constructor | Ecosystems can be tested without a registry |

Patterns are there to keep the code simple. A pattern that does not remove a concrete problem is not used. Inheritance is one level deep: `Ecosystem` and its implementations.

Python 3.12 or later, asynchronous. Runtime dependencies: FastAPI, uvicorn, httpx, pydantic-settings, cachetools, semver, packaging, python-multipart, defusedxml.

## 3. The ecosystem interface

Validated with npm, Python and Maven, it is considered stable.

### What the core provides

```python
@dataclass(frozen=True)
class Location:
    """Where a package lives."""

    ecosystem: str
    package: str  # Normalized package name
    repository: str  # Without the namespace


@dataclass(frozen=True)
class Upload:
    """One published file, already validated by the ecosystem."""

    package: str  # As declared by the client, not normalized
    version: str
    tag: str  # OCI tag, unique for this file
    filename: str
    content: bytes
    metadata: dict[str, Any]  # Stored as the OCI config blob
    aliases: frozenset[str] = frozenset()  # Extra tags, such as npm dist-tags
    aliases_if_first: frozenset[str] = frozenset()  # Added when the package is new


@dataclass(frozen=True)
class Artifact:
    """One file read back from the registry."""

    tag: str
    filename: str
    digest: str
    size: int
    created: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class Listing:
    """All the files of a package that this user may see."""

    package: str
    artifacts: tuple[Artifact, ...]
    aliases: dict[str, str]  # Alias -> tag
```

### What an ecosystem implements

```python
class Ecosystem(ABC):
    """Translates one package manager's protocol to and from OCI artifacts."""

    name: ClassVar[str]  # "npm": used in URLs, repository names and media types
    public_url: ClassVar[str]  # Where public packages are redirected

    def __init__(self, store: ArtifactStore, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    # --- Names ---------------------------------------------------------

    @abstractmethod
    def normalize(self, raw_name: str) -> str:
        """Return the canonical package name, or raise InvalidName.

        Must accept every public name, even those that `repository` cannot represent.
        """

    @abstractmethod
    def repository(self, package: str) -> str:
        """Return the OCI repository name, or raise InvalidName. Two packages must never share one."""

    @abstractmethod
    def tag_for(self, package: str, filename: str) -> str:
        """Return the OCI tag that holds this file."""

    # --- Protocol ------------------------------------------------------

    @abstractmethod
    def router(self) -> APIRouter:
        """Return the URLs this package manager calls."""

    @abstractmethod
    def parse_upload(self, request: Request, body: bytes) -> Upload:
        """Validate a publish request, or raise InvalidUpload."""

    @abstractmethod
    def render_listing(self, listing: Listing, base_url: str, request: Request) -> Response:
        """Build the index page that clients read to choose a version."""
```

### What an ecosystem gets for free

`Ecosystem` also contains three ready-made handlers, which `router()` connects to URLs:

| Handler | Steps, always in this order |
|---|---|
| `serve_listing` | normalize the name → redirect if public → list with the user's credentials → `render_listing` |
| `serve_file` | normalize the name → redirect if public → `tag_for` → stream the file |
| `receive_upload` | if the URL contains the name: refuse if public → check credentials → read the body within the limit → `parse_upload` → normalize the declared name → refuse if public or different from the URL → store, refusing to overwrite |

An ecosystem can add handlers for features only it has, such as npm dist-tags.

### Checklist for a new ecosystem

1. Create `ecosystems/<name>/` with a class that implements `Ecosystem`.
2. Add it to the list in `ecosystems/__init__.py`.
3. Describe its requests in `tests/support/ecosystems.py`, so that the shared contract tests run against it, and add tests with its real clients.
4. Document its client configuration in `docs/ecosystems/`, and link it from `README.md`.

**Acceptance rule:** adding an ecosystem must not change `core/` or the other ecosystems. If it seems necessary, the change to `core/` goes first, in its own pull request, with the reason explained.

## 4. Code guidelines

The code is written for the person who will read it next.

### Language
**Everything is in English**: code, comments, docstrings, log and error messages, documentation, commit messages, issues and pull requests.

### Simplicity
- Existing libraries come first. We write our own only when they have strong limitations or security problems, shown by a test and recorded in §14.
- One module, one responsibility. A file that passes about 300 lines is probably doing two things.
- Short functions, with names that say what they do. No abbreviations that need explaining.
- The plain solution wins over the clever one.
- No code for future needs: it is added when it is needed.
- Type hints everywhere.

### Comments
- Every module starts with a docstring that says what it is for.
- Every public class and function has a docstring, even a single line.
- Longer files are divided into sections with a separator, in reading order.
- Inside a function, a short comment introduces each logical step.
- Where a choice is not obvious, the comment explains **why**.
- A comment never repeats what the line already says, and is updated together with the code.

```python
# --- Publishing --------------------------------------------------------


async def publish(self, repository: str, upload: Upload, user: Credentials) -> None:
    """Store a new file. Raises Conflict if it already exists."""
    # Published files are immutable: refuse to overwrite.
    existing = await self.registry.tags(repository, user)
    if upload.tag in existing:
        raise Conflict(f"{upload.filename} is already published")

    # Upload the content first, so the tag never points to a missing blob.
    layer = await self.registry.push_blob(repository, upload.content, user)
    ...
```

### Automatic checks
CI rejects a pull request that fails formatting and linting (ruff), type checking (mypy), the dependency rule of §2, or the tests. Clarity of comments and structure is checked in review.

## 5. How packages are stored

**One rule: one published file = one OCI manifest = one tag.**

| | npm | Python | Maven |
|---|---|---|---|
| Package | `@acme/ui` | `acme-utils` | `com.acme:core` |
| Repository | `<ns>/npm_acme_ui` | `<ns>/pypi_acme-utils` | `<ns>/maven_com-acme_core_<hash>` |
| Files per version | 1 | many (wheels, sdist) | many (pom, jar, sources) |
| Tag | `1.2.0` | `1.2.0-<hash>` | `1.2.0-<hash>` |
| Aliases | dist-tags: `latest`, `beta` | none | none |

In a tag, `<hash>` is the first 12 hexadecimal characters of the SHA-256 of the file name. In a repository, of the package name.

**Why one tag per file.** pyoci uses one index per version, which must be read and rewritten for every uploaded file: two simultaneous uploads can erase each other. With one tag per file the problem does not exist, even with several replicas.

**Why flat names.** Docker Hub accepts a single level below the namespace.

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

`vnd.oci-proxy.tag` is the tag of the file: any other tag on the same manifest is an alias.

> Media types and annotations stay in the stored data forever: they do not change after the first release.

### Naming rules
A repository is `<ecosystem>_<group>_<name>`, or `<ecosystem>_<name>` where there are no groups. `_` only separates the parts, so two packages never share a repository. One function in `core/storage/names.py` applies the rule for every ecosystem.

Each part keeps lowercase letters, digits and single hyphens. If anything else is in the name, it becomes `-`, and a hash of the original name is added at the end: `com.acme:core` and `com-acme:core` stay apart.

- **npm:** private packages need a scope. Versions with `+build` are rejected.
- **Python:** names are normalized as in PEP 503, so they never need the hash. In the tag, `+` becomes `-` and `!` becomes `_`; the original version stays in the metadata.
- **Maven:** almost every group has a dot, so almost every repository has the hash.

> Like media types, these names do not change after the first release: existing packages would not be found.

Manifests not written by oci-proxy are ignored.

## 6. npm API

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

On publish, oci-proxy verifies that:
- the SHA-512 and SHA-1 hashes match the content;
- the name and version in the `package.json` **inside the tarball** are the declared ones;
- dist-tags point to the version being published.

The first published version always receives `latest`.

## 7. Python API

| Request | Behavior |
|---|---|
| `GET /pypi/simple/<name>/` | File list, as HTML (PEP 503) and JSON (PEP 691) |
| `GET /pypi/files/<name>/<file>` | Download, streamed |
| `GET /pypi/files/<name>/<file>.metadata` | Metadata only (PEP 658), wheels only, to resolve dependencies without downloading the wheel |
| `POST /pypi/legacy/` | Upload from twine, uv, poetry; 409 if the file exists |
| `GET /pypi/simple/<non-private>/` | Redirect to PyPI |

On publish, oci-proxy verifies the SHA-256, that the file name is a valid wheel or sdist, and that the name and version match the ones in the form and in the metadata inside. `requires-python` must be exposed, otherwise pip may choose incompatible versions.

`PYPI_PRIVATE` uses normalized names: a pattern with `_`, `.` or `--` would match nothing and send private names to PyPI, so it stops the startup.

Yanking (PEP 592) and `.zip` sdists are not supported.

## 8. Private and public packages

The configuration declares which names are private, with one pattern syntax for every ecosystem.

1. **Private name:** looked up **only** in the registry. If missing, 404. The public registry is never tried.
2. **Any other name:** 302 redirect to the public registry. Publishing it returns 403.

This way, an outsider who publishes one of your internal names on PyPI cannot get it installed. This matters a lot with pip: `--extra-index-url` mixes the two indexes and offers no such protection, so only `--index-url` must be used.

The redirect must never carry credentials.

## 9. Authentication

- The client sends the user name and password (or token) **of the Docker registry**. oci-proxy forwards them and the registry decides.
- Schemes towards the registry: none, Basic (`htpasswd`), Bearer (Docker Hub, Harbor, GHCR).
- The `npm login` token is `user:password` in base64, as in `~/.docker/config.json`: treat it as a password.
- **One registry per instance**, set by the administrator. The client never chooses it.

## 10. Security requirements

1. Cached data is served only after the registry has accepted that user's credentials for that repository.
2. Credentials never appear in logs, and are never sent to hosts other than the registry and its token service.
3. With an HTTPS registry, the token service must be HTTPS.
4. A published version cannot be overwritten.
5. Request size and decompressed size are limited.
6. Credentials are verified before reading the body of an upload.
7. A warning is logged at startup if the registry accepts anonymous users.
8. The container runs without root and with a read-only filesystem.
9. TLS is handled by a reverse proxy in front of the service.

**Known limitation:** two replicas that receive the same version at the same instant can overwrite each other, because OCI has no conditional write. Immutable tags on the registry, where available, or a single replica avoid this.

## 11. Docker Hub

- `docker.io` is translated to `registry-1.docker.io`; the namespace is the user or the organization.
- **Main risk: a repository created by a push may be public**, depending on the namespace's default privacy. On Docker Hub, therefore, by default:
  - publishing to a repository that anonymous users can read is refused (`REQUIRE_PRIVATE`);
  - creating new repositories is refused until `ALLOW_CREATE=true` is set, to be enabled after setting the default privacy to Private.
- Every package needs its own repository: the plan's limit on private repositories applies.
- Manifest reads count towards pull limits: use `HEAD` requests and caching by digest.
- An empty repository answers like a missing one, so `ALLOW_CREATE` is needed for its first publish too.
- **Still to be verified with a real account:** the privacy of repositories created by a push, tag deletion.

## 12. Configuration

| Variable | Default | Notes |
|---|---|---|
| `OCI_REGISTRY` | required | `https://registry.internal`, `docker.io` |
| `OCI_NAMESPACE` | required | For example `packages`, or the Docker Hub user |
| `PUBLIC_URL` | from the request | Address seen by clients; recommended in production |
| `<ECOSYSTEM>_PRIVATE` | empty | `NPM_PRIVATE=@acme/*`, `PYPI_PRIVATE=acme-*,internal-tool`, `MAVEN_PRIVATE=com.acme:*,com.acme.*:*` |
| `PUBLIC_REDIRECT` | `true` | If `false`, public packages return 404 |
| `REQUIRE_PRIVATE` | `true` only on Docker Hub | |
| `ALLOW_CREATE` | `false` only on Docker Hub | |
| `MAX_BODY_MB` | `100` | |

`<ECOSYSTEM>_PRIVATE` is read by the core for every registered ecosystem, so a new one needs no configuration code. An ecosystem without private names does not accept uploads.

### Clients

```ini
# .npmrc
registry=https://packages.example.com/npm/
//packages.example.com/npm/:_auth=${OCI_PROXY_AUTH}
```

```bash
pip install --index-url https://USER:TOKEN@packages.example.com/pypi/simple/ acme-utils
twine upload --repository-url https://packages.example.com/pypi/legacy/ dist/*
```

## 13. Phases

| Phase | Content | Done when |
|---|---|---|
| 0. Foundation | `Ecosystem` interface, core and npm, CI, Dockerfile, license | Current tests pass in CI, and so does the dependency rule |
| 1. npm | Prefixed names, routes under `/npm/`, public redirect | Publish and install with npm; install with pnpm and yarn |
| 2. Python | API of §7 | Publish with twine and uv, install with pip, uv and poetry, **with no change to `core/` in the same pull request** |
| 3. Release 0.1 | Docker Hub verified, documentation, signed multi-architecture image | Real test on both registries |
| 4. Maven | Deploy and resolution, `maven-metadata.xml`, checksums. No SNAPSHOT at first | Deploy and resolve with Maven and Gradle (§16) |

### Tests
- **Contract tests:** one shared suite that every ecosystem must pass: immutable files, access control, no name collisions, no private lookup on public registries.
- **End-to-end tests:** **real clients** against a **real `registry:3`**, in three modes: open, `htpasswd`, token. Installs always use an **empty cache**, otherwise clients reuse the file they just published and hide errors.
- **Access cases:** read-only user, user without access, cache filled by another user.
- **Interoperability:** `oras pull` can download a package without oci-proxy.

### Open source requirements
`README.md`, `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md` (with the checklist of §3 and the guidelines of §4), changelog, semantic versioning, automatic dependency updates. pyoci (MIT) is credited as inspiration; if its code is copied, its copyright notice is kept.

## 14. Decisions

| # | Decision | Status |
|---|---|---|
| D1 | Name | **Decided:** `oci-proxy` |
| D2 | Keep public packages in the registry | Proposed: no in v1, redirect only. To be reconsidered if offline work is needed |
| D3 | License | Proposed: Apache-2.0, which includes an explicit patent grant |
| D4 | Several registries per instance | Proposed: no, one instance per registry |
| D5 | Library for the OCI client | **Internal client**, the only exception to "libraries first". Tested in December 2026 against `registry:3`. oras-py 0.2.44: deleting an alias deletes the version, push fails with token authentication, and `get_manifest` uses the server's own `docker login` instead of the user's credentials. python-dxf 12.1.1: refuses to authenticate over HTTP, so it excludes registries on an internal network. To be reconsidered if that changes |
| D6 | Language and code guidelines | **Decided:** English everywhere, rules of §4 |
| D7 | Extensibility | **Decided:** common interface of §3 |
| D8 | Repository names | **Decided:** `<ecosystem>_<group>_<name>`, with a hash when a part has characters other than lowercase letters, digits and single `-`. The Docker Hub website refuses `__`, and its documentation does not allow `.`. A `-` between the parts would be ambiguous: `@acme/ui-kit` and `@acme-ui/kit` |

## 15. Current state

Done: phases 0, 1, 2 and 4. npm (§6), Python (§7) and Maven (§16) pass the same contract tests. Phase 3, the release, is next.

Verified against `registry:3` (v3.1.5), in open, `htpasswd` and token mode:
- publish and install with npm, install with pnpm and yarn, with a clean cache and public dependencies through the redirect;
- publish with twine, uv and poetry, install with pip, uv and poetry, also from an sdist;
- deploy and resolve with Maven 3.8 and 3.10 and with Gradle 9, with strict checksums and version ranges;
- dist-tags, immutable files, scopes without collisions;
- read-only users, users without permissions, cache filled by another user;
- the Docker image, without root and with a read-only filesystem, through `docker-compose.yaml` (`htpasswd` mode only).

CI runs these checks on every push, with the dependency versions of `uv.lock`.

A load test on one machine, with 100 clients, a package of 300 versions and 50 MB files, gave no errors, and downloads did not increase memory use. One process answers about 150 package lists per second, limited by its CPU.

Verified by hand on Docker Hub, in private repositories created on the website: npm, with the names of D8; Python and Maven, with their files in a test repository, before D8 was decided.

Not verified yet: the open points of §11, `maven-plugin` packages.

## 16. Maven API

A package is `group:artifact`. All requests are paths in the standard repository layout, used by both Maven and Gradle.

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

**Private names.** `MAVEN_PRIVATE` patterns are written as `group:artifact`: `com.acme:*` is one group, `com.acme.*:*` its subgroups. A pattern without `:` stops the startup, because it would match nothing. Paths that do not name a package, such as the metadata of a whole group, return 404 if they may belong to a private one: they are never redirected.

**Partial deploys.** Files are published one at a time. If a deploy stops half way, publishing the same version again fails with 409: delete its tags in the registry, or publish a new version.

**Not supported:** SNAPSHOT versions, which return 405 because our files never change, and plugin prefixes (`mvn acme:run`): use the full coordinates.
