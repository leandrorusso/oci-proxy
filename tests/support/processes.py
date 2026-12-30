"""Starts real servers, each on a port chosen by the operating system.

Choosing a free port ourselves would let two test runs pick the same one.
"""

import os
import re
import subprocess
import sys
import time
from contextlib import contextmanager
from uuid import uuid4

_ADDRESS = re.compile(r"(?:listening on |running on http://)(127\.0\.0\.1:[1-9]\d*)")


@contextmanager
def running(command, log_file, env=None):
    """Run a server until the end of the block, and return its address."""
    with open(log_file, "w") as log:
        process = subprocess.Popen(command, stdout=log, stderr=log, env=os.environ | (env or {}))
        try:
            yield _wait_for_address(process, log_file)
        finally:
            process.terminate()
            process.wait(10)


@contextmanager
def running_proxy(tmp, registry_url, **env):
    """Run oci-proxy and return its address."""
    env = {
        "OCI_REGISTRY": registry_url,
        "OCI_NAMESPACE": "packages",
        "NPM_PRIVATE": "@corp/*,@one/*,@two/*",
        "PYPI_PRIVATE": "corp-*",
        "MAVEN_PRIVATE": "com.corp:*,com.corp.*:*",
        "HOST": "127.0.0.1",
        "PORT": "0",
    } | env
    command = [sys.executable, "-m", "oci_proxy"]
    with running(command, tmp / f"proxy-{uuid4().hex}.log", env) as url:
        yield url


def _wait_for_address(process, log_file):
    """Both servers log their address once they accept connections."""
    for _ in range(300):
        if found := _ADDRESS.search(log_file.read_text()):
            return f"http://{found[1]}"
        if process.poll() is not None:
            break
        time.sleep(0.1)
    raise RuntimeError(f"server not ready: {log_file.read_text()}")
