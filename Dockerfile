FROM python:3.12-slim

# Mounted, not copied: only the installed package ends up in the image.
RUN --mount=type=bind,target=/src,rw pip install --no-cache-dir /src

USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', '8080')}/health\")"]
CMD ["oci-proxy"]
