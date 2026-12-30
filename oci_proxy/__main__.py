"""Command line entry point: read the settings and start the server."""

import logging
import os
import sys

import uvicorn

from oci_proxy.app import create_app
from oci_proxy.core.config import ConfigError, Settings
from oci_proxy.ecosystems import ECOSYSTEMS


def main() -> None:
    """Start the proxy."""
    logging.basicConfig(
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
        format="%(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)

    try:
        settings = Settings.load([ecosystem.name for ecosystem in ECOSYSTEMS])
        app = create_app(settings)
    except ConfigError as error:
        sys.exit(f"Configuration error: {error}")

    uvicorn.run(
        app,
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "8080")),
        log_config=None,
        proxy_headers=True,
        forwarded_allow_ips=os.environ.get("FORWARDED_ALLOW_IPS", "127.0.0.1"),
    )


if __name__ == "__main__":
    main()
