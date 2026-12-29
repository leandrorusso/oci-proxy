"""The users known to the test registry."""

import base64

PASSWORDS = {"writer": "w-secret", "reader": "r-secret", "outsider": "o-secret"}
PERMISSIONS = {"writer": {"pull", "push", "delete"}, "reader": {"pull"}, "outsider": set()}


def encoded(user):
    """Base64 of user:password."""
    return base64.b64encode(f"{user}:{PASSWORDS[user]}".encode()).decode()
