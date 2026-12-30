"""Reads and writes package files.

Cached data is safe to use only once the registry has accepted the user for that repository:
`listing` and `find_allowed` ask first, `find` must be followed by a call made as the same user.
"""

import asyncio
import json
import logging
from weakref import WeakValueDictionary

from oci_proxy.core.cache import Cache
from oci_proxy.core.config import Settings
from oci_proxy.core.errors import Conflict, Forbidden, InvalidUpload, NotSupported, RegistryError
from oci_proxy.core.registry import Credentials, Download, Registry
from oci_proxy.core.storage.manifest import build_manifest, is_ours, read_artifact
from oci_proxy.core.storage.models import Artifact, Listing, Location, Upload

log = logging.getLogger("oci_proxy")

_DIGEST_LIFETIME = 600
_MAX_CACHED = 10_000
_MAX_PARALLEL_READS = 16


class ArtifactStore:
    """The packages kept in one namespace of the registry."""

    def __init__(self, registry: Registry, settings: Settings) -> None:
        self._registry = registry
        self._settings = settings
        # (repository, tag) -> digest, and (repository, digest) -> file.
        self._digests: Cache[tuple[str, str], str] = Cache(_MAX_CACHED)
        self._artifacts: Cache[tuple[str, str], Artifact] = Cache(_MAX_CACHED)
        self._publish_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
        self._reads = asyncio.Semaphore(_MAX_PARALLEL_READS)

    async def check_credentials(self, user: Credentials | None) -> None:
        """Raise unless the registry accepts this user."""
        await self._registry.ping(user)

    # --- Reading -------------------------------------------------------

    async def listing(self, location: Location, user: Credentials | None) -> Listing:
        """Return every file of a package."""
        # Never cached: this is the access check for everything below.
        tags = await self._registry.tags(self._path(location), user)
        found = await asyncio.gather(*(self._read(location, tag, user) for tag in tags))
        by_tag = {tag: artifact for tag, artifact in zip(tags, found, strict=True) if artifact}
        return Listing(
            package=location.package,
            artifacts=tuple(a for tag, a in by_tag.items() if a.tag == tag),
            aliases={tag: a.tag for tag, a in by_tag.items() if a.tag != tag and a.tag in by_tag},
        )

    async def find(self, location: Location, tag: str, user: Credentials | None) -> Artifact | None:
        """Return one file, or None. May answer from the cache: see the module docstring."""
        artifact = await self._read(location, tag, user)
        return artifact if artifact and artifact.tag == tag else None

    async def find_allowed(
        self, location: Location, tag: str, user: Credentials | None
    ) -> Artifact | None:
        """Like `find`, but always ask the registry whether this user may read."""
        if await self._registry.digest(self._path(location), tag, user) is None:
            return None
        return await self.find(location, tag, user)

    async def open(
        self, location: Location, artifact: Artifact, user: Credentials | None
    ) -> Download:
        """Start downloading a file."""
        return await self._registry.open_blob(self._path(location), artifact.digest, user)

    async def _read(
        self, location: Location, tag: str, user: Credentials | None
    ) -> Artifact | None:
        """Return what a tag or an alias points to. None if it is missing or not ours."""
        path = self._path(location)
        async with self._reads:
            known = self._digests.get((path, tag))
            digest = known or await self._registry.digest(path, tag, user)
            if digest is None:
                return None

            artifact = self._artifacts.get((path, digest))
            if artifact is None:
                manifest = json.loads(await self._registry.manifest(path, digest, user))
                if not is_ours(manifest, location):
                    log.warning("ignoring %s:%s: not written by oci-proxy", path, tag)
                    return None
                config = await self._registry.blob(path, manifest["config"]["digest"], user)
                artifact = read_artifact(manifest, json.loads(config))
                self._artifacts.put((path, digest), artifact)

        # Files are immutable, aliases move: only the former can be remembered.
        if artifact.tag == tag and not known:
            self._digests.put((path, tag), digest, _DIGEST_LIFETIME)
        return artifact

    # --- Publishing ----------------------------------------------------

    async def publish(self, location: Location, upload: Upload, user: Credentials | None) -> None:
        """Store a new file. Raises Conflict if it already exists."""
        path = self._path(location)
        try:
            config = json.dumps(upload.metadata, ensure_ascii=False, allow_nan=False).encode()
        except ValueError as error:  # NaN or broken Unicode could not be served later.
            raise InvalidUpload("the metadata cannot be stored as JSON") from error

        async with self._publish_locks.setdefault(path, asyncio.Lock()):
            existing = await self._existing_tags(path, user)
            await self._check_privacy(path, is_new=not existing)
            # Published files are immutable: refuse to overwrite.
            if upload.tag in existing:
                raise Conflict(f"{upload.filename} is already published")

            # Upload the content first, so the tag never points to a missing blob.
            await self._registry.push_blob(path, upload.content, user)
            await self._registry.push_blob(path, config, user)
            manifest = build_manifest(location, upload, config)
            await self._registry.push_manifest(path, upload.tag, manifest, user)

            aliases = upload.aliases if existing else upload.aliases | upload.aliases_if_first
            for alias in sorted(aliases):
                await self._registry.push_manifest(path, alias, manifest, user)
        log.info("published %s to %s", upload.filename, path)

        # The registry decides the privacy of a new repository: check what it did.
        if self._settings.require_private and await self._is_public(path):
            log.error("%s IS PUBLIC: make it private now, %s is exposed", path, upload.filename)

    async def _existing_tags(self, path: str, user: Credentials | None) -> list[str]:
        try:
            return await self._registry.tags(path, user)
        except RegistryError as error:
            # Only 404 means "new". Guessing on 401 or 403 could overwrite a published file.
            if error.status == 404:
                return []
            raise

    async def _check_privacy(self, path: str, is_new: bool) -> None:
        """Refuse to publish where strangers could read, or where we cannot tell."""
        if self._settings.require_private and await self._is_public(path):
            raise Forbidden(f"refusing to publish: the repository {path} is public")
        if is_new and not self._settings.allow_create:
            raise Forbidden(
                f"refusing to create {path}: the registry may make it public. Set the default "
                "privacy of the namespace to Private, then set ALLOW_CREATE=true"
            )

    async def _is_public(self, path: str) -> bool:
        try:
            await self._registry.tags(path, None)
        except RegistryError as error:
            if error.status in {401, 403, 404}:
                return False
            raise
        return True

    # --- Aliases -------------------------------------------------------

    async def set_alias(
        self, location: Location, alias: str, tag: str, user: Credentials | None
    ) -> None:
        """Point an alias to an existing file."""
        path = self._path(location)
        manifest = await self._registry.manifest(path, tag, user)
        await self._registry.push_manifest(path, alias, manifest, user)

    async def remove_alias(self, location: Location, alias: str, user: Credentials | None) -> None:
        """Delete an alias. The file stays."""
        try:
            await self._registry.delete_tag(self._path(location), alias, user)
        except RegistryError as error:
            if error.status == 405:
                raise NotSupported("the registry does not allow deleting tags") from error
            raise

    def _path(self, location: Location) -> str:
        """Return the full repository name."""
        return f"{self._settings.namespace}/{location.repository}"
