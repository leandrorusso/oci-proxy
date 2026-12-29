"""Puts the pieces together: settings, registry, storage, ecosystems."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from oci_proxy import __version__
from oci_proxy.core.config import Settings
from oci_proxy.core.errors import ProxyError, RegistryError
from oci_proxy.core.http.errors import error_response
from oci_proxy.core.registry import Registry
from oci_proxy.core.storage import ArtifactStore
from oci_proxy.ecosystems import ECOSYSTEMS

log = logging.getLogger("oci_proxy")


def create_app(settings: Settings) -> FastAPI:
    """Build the application."""
    registry = Registry(settings.registry_url)
    store = ArtifactStore(registry, settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with registry:
            _log_private_names(settings)
            await _warn_if_open(registry, settings)
            yield

    app = FastAPI(title="oci-proxy", version=__version__, lifespan=lifespan)
    app.add_exception_handler(ProxyError, error_response)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    for ecosystem in ECOSYSTEMS:
        app.include_router(ecosystem(store, settings).router(), prefix=f"/{ecosystem.name}")
    return app


def _log_private_names(settings: Settings) -> None:
    """Show what is private: a typo here would send private names to the public registry."""
    for ecosystem, patterns in settings.private.items():
        if patterns:
            log.info("%s private names: %s", ecosystem, ", ".join(patterns))
        else:
            log.warning("%s_PRIVATE is empty: uploads are refused", ecosystem.upper())


async def _warn_if_open(registry: Registry, settings: Settings) -> None:
    """Warn when the registry has no access control."""
    try:
        await registry.ping(None)
        log.warning("%s accepts anonymous users: anyone can publish", settings.registry_url)
    except RegistryError as error:
        if error.status != 401:
            log.warning("registry check failed (%s): %s", error.status, error.message)
