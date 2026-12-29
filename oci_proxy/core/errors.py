"""Errors that become an HTTP response."""


class ProxyError(Exception):
    """Base class: a status code and a message for the user."""

    status = 500

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidName(ProxyError):
    """A package name that is malformed or cannot be stored."""

    status = 400


class InvalidUpload(ProxyError):
    """A publish request that fails validation."""

    status = 400


class Unauthorized(ProxyError):
    """Missing or malformed credentials."""

    status = 401


class Forbidden(ProxyError):
    """An operation refused by the proxy itself."""

    status = 403


class NotFound(ProxyError):
    """No such package or file."""

    status = 404


class NotSupported(ProxyError):
    """An operation that exists in the protocol but not here."""

    status = 405


class Conflict(ProxyError):
    """The file is already published."""

    status = 409


class TooLarge(ProxyError):
    """The request body exceeds the limit."""

    status = 413


class RegistryError(ProxyError):
    """The Docker registry refused a request or could not be reached."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
