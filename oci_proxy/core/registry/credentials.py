"""The user name and password a client sent."""

import base64
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Credentials:
    """Credentials of the Docker registry, forwarded as they are."""

    username: str
    password: str = field(repr=False)  # Never in logs.

    @property
    def encoded(self) -> str:
        """Base64 of user:password, as in ~/.docker/config.json."""
        return base64.b64encode(f"{self.username}:{self.password}".encode()).decode()
