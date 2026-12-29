"""The in-memory cache. The only module that knows cachetools."""

import math

from cachetools import TLRUCache


class Cache[K, V]:
    """Keeps the most recently used entries, each until its own expiry."""

    def __init__(self, max_entries: int) -> None:
        # Key -> (value, lifetime in seconds)
        self._entries: TLRUCache[K, tuple[V, float]] = TLRUCache(
            max_entries, ttu=lambda _, entry, now: now + entry[1]
        )

    def get(self, key: K) -> V | None:
        """Return a value, or None if it is missing or expired."""
        entry = self._entries.get(key)
        return entry[0] if entry else None

    def put(self, key: K, value: V, lifetime: float = math.inf) -> None:
        """Add a value, dropping the least recently used when full."""
        self._entries[key] = (value, lifetime)

    def forget(self, key: K) -> None:
        """Remove a value, if present."""
        self._entries.pop(key, None)
