"""The token service misbehaves, or tries to steal credentials."""

import asyncio

import httpx
import pytest

from oci_proxy.core.errors import RegistryError
from oci_proxy.core.registry import Credentials, Registry


def ping(registry_url, realm, token_answer):
    """Ping a registry that sends clients to `realm`. Return the hosts that got credentials."""
    trusted_with_credentials = []

    def handle(request):
        if "authorization" in request.headers:
            trusted_with_credentials.append(request.url.host)
        if request.url.host == "registry":
            challenge = f'Bearer realm="{realm}",service="s"'
            return httpx.Response(401, headers={"WWW-Authenticate": challenge})
        if isinstance(token_answer, Exception):
            raise token_answer
        return token_answer

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handle)) as http:
            await Registry(registry_url, http).ping(Credentials("user", "password"))

    with pytest.raises(RegistryError) as raised:
        asyncio.run(run())
    return raised.value.status, trusted_with_credentials


@pytest.mark.parametrize(
    "answer, status",
    [
        (httpx.ConnectError("down"), 502),
        (httpx.Response(200, text="not json"), 502),
        (httpx.Response(200, json=[]), 502),
        (httpx.Response(200, json={}), 502),
        (httpx.Response(500), 502),
        (httpx.Response(429), 429),
        (httpx.Response(401), 401),
    ],
)
def test_token_service_failures(answer, status):
    assert ping("https://registry", "https://auth/token", answer)[0] == status


def test_credentials_are_not_sent_over_plain_http():
    status, hosts = ping("https://registry", "http://auth/token", httpx.Response(200))
    assert status == 502 and hosts == []
