"""Minimal client for the OCI distribution API.

Every call carries the credentials of the user who made the request, so the registry stays
the only place where access is decided.
"""

import hashlib
from typing import Self
from urllib.parse import quote

import httpx

from oci_proxy import __version__
from oci_proxy.core.errors import RegistryError
from oci_proxy.core.registry.auth import Access, Authenticator
from oci_proxy.core.registry.credentials import Credentials
from oci_proxy.core.registry.download import Download

MANIFEST_TYPE = "application/vnd.oci.image.manifest.v1+json"


def sha256_digest(data: bytes) -> str:
    """Return the OCI digest of some content."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


class Registry:
    """Reads and writes tags, manifests and blobs."""

    def __init__(self, url: str, http: httpx.AsyncClient | None = None) -> None:
        self._url = httpx.URL(url)
        self._http = http or _http_client()
        self._auth = Authenticator(self._url, self._http)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self._http.aclose()

    # --- Reading -------------------------------------------------------

    async def ping(self, user: Credentials | None) -> None:
        """Raise unless the registry accepts these credentials."""
        await self._send("GET", "/v2/", Access(user), expect=200)

    async def is_open(self) -> bool:
        """Tell whether the registry works without any authentication."""
        # No token here: Docker Hub gives one to anonymous users too, only to read public images.
        response = await self._send_once("GET", self._url.join("/v2/"), None, None, None, False)
        if response.status_code not in {200, 401}:
            raise await _error(response)
        return response.status_code == 200

    async def tags(self, repository: str, user: Credentials | None) -> list[str]:
        """Return every tag of a repository."""
        access = Access(user, repository)
        tags: list[str] = []
        page: str | httpx.URL | None = f"/v2/{repository}/tags/list"
        while page:
            response = await self._send("GET", page, access, expect=200)
            tags += response.json().get("tags") or []
            following = response.links.get("next")
            page = response.url.join(following["url"]) if following else None
        return tags

    async def digest(self, repository: str, tag: str, user: Credentials | None) -> str | None:
        """Return the digest a tag points to, or None if the tag does not exist."""
        path = _manifest_path(repository, tag)
        accept = {"Accept": MANIFEST_TYPE}
        try:
            # HEAD does not count towards Docker Hub's pull limits.
            response = await self._send(
                "HEAD", path, Access(user, repository), expect=200, headers=accept
            )
        except RegistryError as error:
            if error.status == 404:
                return None
            raise
        digest = response.headers.get("docker-content-digest")
        return digest or sha256_digest(await self.manifest(repository, tag, user))

    async def manifest(self, repository: str, reference: str, user: Credentials | None) -> bytes:
        """Return a manifest, by tag or by digest."""
        path = _manifest_path(repository, reference)
        accept = {"Accept": MANIFEST_TYPE}
        response = await self._send(
            "GET", path, Access(user, repository), expect=200, headers=accept
        )
        if reference.startswith("sha256:"):
            _check_digest(response.content, reference)
        return response.content

    async def blob(self, repository: str, digest: str, user: Credentials | None) -> bytes:
        """Return a small blob, checked against its digest."""
        path = f"/v2/{repository}/blobs/{digest}"
        response = await self._send("GET", path, Access(user, repository), expect=200)
        _check_digest(response.content, digest)
        return response.content

    async def open_blob(self, repository: str, digest: str, user: Credentials | None) -> Download:
        """Start a streaming download."""
        path = f"/v2/{repository}/blobs/{digest}"
        access = Access(user, repository)
        return Download(await self._send("GET", path, access, expect=200, stream=True))

    # --- Writing -------------------------------------------------------

    async def push_blob(self, repository: str, content: bytes, user: Credentials | None) -> None:
        """Upload some content."""
        access = Access(user, repository, "pull,push")
        started = await self._send("POST", f"/v2/{repository}/blobs/uploads/", access, expect=202)
        location = started.url.join(started.headers["location"])
        await self._send(
            "PUT",
            location.copy_merge_params({"digest": sha256_digest(content)}),
            access,
            expect=201,
            headers={"Content-Type": "application/octet-stream"},
            content=content,
        )

    async def push_manifest(
        self, repository: str, tag: str, manifest: bytes, user: Credentials | None
    ) -> None:
        """Create a tag, or move it."""
        await self._send(
            "PUT",
            _manifest_path(repository, tag),
            Access(user, repository, "pull,push"),
            expect=201,
            headers={"Content-Type": MANIFEST_TYPE},
            content=manifest,
        )

    async def delete_tag(self, repository: str, tag: str, user: Credentials | None) -> None:
        """Delete one tag."""
        # By tag, never by digest: that would delete every tag on the same manifest.
        access = Access(user, repository, "pull,push,delete")
        await self._send("DELETE", _manifest_path(repository, tag), access, expect=202)

    # --- Transport -----------------------------------------------------

    async def _send(
        self,
        method: str,
        target: str | httpx.URL,
        access: Access,
        *,
        expect: int,
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
        stream: bool = False,
    ) -> httpx.Response:
        """Send a request, authenticating if the registry asks for it."""
        url = self._url.join(target)
        # Uploads may continue on another host, which must not see the credentials.
        is_registry = (url.host, url.port) == (self._url.host, self._url.port)
        if is_registry:
            # Registries behind a TLS proxy often advertise http:// locations.
            url = url.copy_with(scheme=self._url.scheme)
        authorization = self._auth.known_header(access) if is_registry else None

        response = await self._send_once(method, url, authorization, headers, content, stream)
        if response.status_code == 401 and is_registry:
            await response.aclose()
            answer = await self._auth.answer(response.headers.get_list("www-authenticate"), access)
            if answer is None or answer == authorization:
                raise RegistryError(401, "the registry requires valid credentials")
            response = await self._send_once(method, url, answer, headers, content, stream)

        if response.status_code != expect:
            raise await _error(response)
        return response

    async def _send_once(
        self,
        method: str,
        url: httpx.URL,
        authorization: str | None,
        headers: dict[str, str] | None,
        content: bytes | None,
        stream: bool,
    ) -> httpx.Response:
        all_headers = dict(headers or {})
        if authorization:
            all_headers["Authorization"] = authorization
        request = self._http.build_request(method, url, headers=all_headers, content=content)
        try:
            # Blobs may redirect to object storage: httpx drops Authorization across hosts.
            return await self._http.send(
                request, stream=stream, follow_redirects=method in {"GET", "HEAD"}
            )
        except httpx.HTTPError as error:
            reason = type(error).__name__
            raise RegistryError(502, f"cannot reach the registry: {reason}") from error


def _http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(60, connect=10),
        limits=httpx.Limits(max_connections=200, max_keepalive_connections=50),
        # Files must arrive byte for byte, not compressed in transit.
        headers={"User-Agent": f"oci-proxy/{__version__}", "Accept-Encoding": "identity"},
    )


def _manifest_path(repository: str, reference: str) -> str:
    return f"/v2/{repository}/manifests/{quote(reference, safe=':')}"


def _check_digest(content: bytes, digest: str) -> None:
    if sha256_digest(content) != digest:
        raise RegistryError(502, "the registry returned content with the wrong digest")


async def _error(response: httpx.Response) -> RegistryError:
    """Describe an unexpected answer, using the registry's own words when there are any."""
    status = response.status_code
    message = f"the registry answered {status}"
    try:
        await response.aread()
        errors = response.json()["errors"]
        message = "; ".join(str(e.get("message") or e["code"]) for e in errors) or message
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass  # The body only improves the message.
    finally:
        await response.aclose()
    return RegistryError(status if 400 <= status < 500 else 502, message)
