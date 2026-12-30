FROM python:3.12-slim

# Links the published image to this repository.
LABEL org.opencontainers.image.source=https://github.com/leandrorusso/oci-proxy
LABEL org.opencontainers.image.licenses=Apache-2.0

# uv and the sources are mounted, not copied: only the installed packages end up in the image.
RUN --mount=from=ghcr.io/astral-sh/uv:0.12.10,source=/uv,target=/bin/uv \
    --mount=type=bind,target=/src,rw \
    UV_PROJECT_ENVIRONMENT=/usr/local uv sync --project /src --frozen --no-editable --no-cache --compile-bytecode

USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', '8080')}/health\")"]
CMD ["oci-proxy"]
