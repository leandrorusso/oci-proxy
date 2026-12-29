"""A file on its way from the registry."""

from collections.abc import AsyncIterator

import httpx


class Download:
    """An open download. It must be read to the end, or closed."""

    def __init__(self, response: httpx.Response) -> None:
        self._response = response

    async def chunks(self) -> AsyncIterator[bytes]:
        """Yield the content, then close."""
        try:
            async for chunk in self._response.aiter_raw():
                yield chunk
        finally:  # Also when the client goes away half way.
            await self.close()

    async def close(self) -> None:
        """Release the connection."""
        await self._response.aclose()
