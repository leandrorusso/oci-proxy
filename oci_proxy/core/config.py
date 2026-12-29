"""Settings, read once from environment variables. The only module that knows pydantic."""

import os
from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Any, Self
from urllib.parse import urlsplit

from pydantic import Field, PositiveInt, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DOCKER_HUB_URL = "https://registry-1.docker.io"
_DOCKER_HUB_HOSTS = {"docker.io", "index.docker.io", "hub.docker.com", "registry-1.docker.io"}
_COMPONENT = r"[a-z0-9]+(?:(?:\.|_|__|-+)[a-z0-9]+)*"


def _is_docker_hub(fields: dict[str, Any]) -> bool:
    return fields["registry_url"] == _DOCKER_HUB_URL


class ConfigError(ValueError):
    """A missing or invalid environment variable."""


class Settings(BaseSettings):
    """The configuration of one instance."""

    model_config = SettingsConfigDict(
        frozen=True,
        env_ignore_empty=True,
        hide_input_in_errors=True,  # A wrong OCI_REGISTRY may contain a password.
    )

    registry_url: str = Field(validation_alias="OCI_REGISTRY")
    namespace: str = Field(
        validation_alias="OCI_NAMESPACE", pattern=rf"^{_COMPONENT}(?:/{_COMPONENT})*$"
    )
    public_url: str | None = Field(default=None, pattern=r"^https?://[^/]+.*[^/]$")
    public_redirect: bool = True
    # A repository created on Docker Hub may be public: be strict there.
    require_private: bool = Field(default_factory=_is_docker_hub)
    allow_create: bool = Field(default_factory=lambda fields: not _is_docker_hub(fields))
    max_body_mb: PositiveInt = 100
    private: dict[str, tuple[str, ...]] = {}  # Ecosystem -> patterns

    @classmethod
    def load(cls, ecosystems: Iterable[str]) -> Self:
        """Read the environment, including <ECOSYSTEM>_PRIVATE. Raises ConfigError."""
        env = {name: os.environ.get(f"{name.upper()}_PRIVATE", "") for name in ecosystems}
        try:
            return cls(private={name: _patterns(value) for name, value in env.items()})
        except ValidationError as error:
            raise ConfigError(_describe(error)) from error

    @property
    def max_body(self) -> int:
        """The size limit of an upload, in bytes."""
        return self.max_body_mb * 1024**2

    def is_private(self, ecosystem: str, package: str) -> bool:
        """Tell whether a package belongs to this registry and never to the public one."""
        # Ignore case: "@Acme/ui" must not escape to the public registry.
        name = package.lower()
        return any(fnmatchcase(name, pattern) for pattern in self.private.get(ecosystem, ()))

    @field_validator("registry_url")
    @classmethod
    def _check_registry(cls, value: str) -> str:
        url = urlsplit(value if "://" in value else f"https://{value}")
        if url.scheme not in {"http", "https"} or not url.hostname:
            raise ValueError("not a valid URL, e.g. https://registry.example.com or docker.io")
        if url.username or url.password:
            raise ValueError("must not contain credentials: each client sends its own")
        if url.path.strip("/") or url.query:
            raise ValueError("must not contain a path: use OCI_NAMESPACE")
        if url.hostname in _DOCKER_HUB_HOSTS:
            return _DOCKER_HUB_URL
        return f"{url.scheme}://{url.netloc}"

    @field_validator("namespace")
    @classmethod
    def _check_namespace(cls, value: str, info: Any) -> str:
        if info.data.get("registry_url") == _DOCKER_HUB_URL and "/" in value:
            raise ValueError("on Docker Hub this is just the user or organization name")
        return value

    @field_validator("public_url", mode="before")
    @classmethod
    def _strip_slash(cls, value: Any) -> Any:
        return value.rstrip("/") if isinstance(value, str) else value


def _patterns(value: str) -> tuple[str, ...]:
    return tuple(pattern.strip().lower() for pattern in value.split(",") if pattern.strip())


def _describe(error: ValidationError) -> str:
    """List the wrong variables, one per line."""
    return "\n".join(
        f"{str(detail['loc'][0]).upper()}: {detail['msg'].removeprefix('Value error, ')}"
        for detail in error.errors()
        # Defaults that depend on a wrong variable: only the cause matters.
        if detail["type"] != "default_factory_not_called"
    )
