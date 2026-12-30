"""Authentication towards the registry: none, Basic, or Bearer with a token service."""

from dataclasses import dataclass
from urllib.request import parse_http_list, parse_keqv_list

import httpx

from oci_proxy.core.cache import Cache
from oci_proxy.core.errors import RegistryError
from oci_proxy.core.registry.credentials import Credentials

_MAX_TOKENS = 5000
_DEFAULT_LIFETIME = 60
_EXPIRY_MARGIN = 10


@dataclass(frozen=True)
class Access:
    """Who wants to do what, and where. A token is valid for exactly one of these."""

    user: Credentials | None
    repository: str | None = None
    actions: str = "pull"


class Authenticator:
    """Finds the Authorization header that the registry expects."""

    def __init__(self, registry_url: httpx.URL, http: httpx.AsyncClient) -> None:
        self._registry_url = registry_url
        self._http = http
        self._tokens: Cache[Access, str] = Cache(_MAX_TOKENS)
        self._uses_basic = False

    def known_header(self, access: Access) -> str | None:
        """Return the header to try first, from what earlier requests taught us."""
        if self._uses_basic:
            return _basic(access.user)
        token = self._tokens.get(access)
        return f"Bearer {token}" if token else None

    async def answer(self, challenges: list[str], access: Access) -> str | None:
        """Turn the challenges of a 401 response into a header. None if there is no way in."""
        self._tokens.forget(access)
        for challenge in challenges:
            scheme, _, parameters = challenge.partition(" ")
            if scheme.lower() == "basic":
                self._uses_basic = True
                return _basic(access.user)
            if scheme.lower() == "bearer":
                token = await self._fetch_token(_parse(parameters), access)
                return f"Bearer {token}"
        raise RegistryError(502, "the registry asked for an unsupported authentication scheme")

    async def _fetch_token(self, challenge: dict[str, str], access: Access) -> str:
        """Ask the token service for a token, and remember it."""
        realm = self._realm(challenge)
        query = {}
        if service := challenge.get("service"):
            query["service"] = service
        if access.repository:
            query["scope"] = f"repository:{access.repository}:{access.actions}"
        headers = {}
        if access.user:
            query["account"] = access.user.username
            headers["Authorization"] = f"Basic {access.user.encoded}"

        try:
            response = await self._http.get(realm.copy_merge_params(query), headers=headers)
        except httpx.HTTPError as error:
            reason = type(error).__name__
            raise RegistryError(502, f"cannot reach the token service: {reason}") from error
        token, lifetime = _read_token(response)

        self._tokens.put(access, token, lifetime - _EXPIRY_MARGIN)
        return token

    def _realm(self, challenge: dict[str, str]) -> httpx.URL:
        """Return the address of the token service, if it is safe to send credentials there."""
        try:
            realm = httpx.URL(challenge.get("realm", ""))
        except httpx.InvalidURL as error:
            raise RegistryError(502, "the registry sent an invalid token service") from error
        allowed = {"https"} if self._registry_url.scheme == "https" else {"http", "https"}
        if realm.scheme not in allowed:
            raise RegistryError(502, "the registry sent an unsafe token service")
        return realm


def _parse(parameters: str) -> dict[str, str]:
    """Read key="value" pairs. Values may contain commas."""
    try:
        return parse_keqv_list(parse_http_list(parameters))
    except ValueError as error:
        raise RegistryError(502, "the registry sent an invalid challenge") from error


def _basic(user: Credentials | None) -> str | None:
    return f"Basic {user.encoded}" if user else None


def _read_token(response: httpx.Response) -> tuple[str, int]:
    """Return the token and its lifetime in seconds."""
    if response.status_code == 401 and "insufficient scope" in response.text:
        # Docker Hub, when an access token is read-only or cannot delete.
        raise RegistryError(403, "this access token does not allow the operation")
    if response.status_code in {400, 401, 403}:
        raise RegistryError(401, "the registry rejected these credentials")
    if response.status_code == 429:
        raise RegistryError(429, "the token service is rate limiting")
    if response.status_code != 200:
        raise RegistryError(502, f"the token service answered {response.status_code}")

    try:
        body = response.json()
        token = body.get("token") or body.get("access_token")
        lifetime = body.get("expires_in") or _DEFAULT_LIFETIME
    except (ValueError, AttributeError) as error:
        raise RegistryError(502, "the token service sent an invalid answer") from error
    if not isinstance(token, str) or not isinstance(lifetime, int):
        raise RegistryError(502, "the token service sent an invalid answer")
    return token, lifetime
