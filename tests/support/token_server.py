"""A token service with the same protocol as auth.docker.io."""

import base64
import datetime
import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import jwt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tests.support.users import PASSWORDS, PERMISSIONS


@contextmanager
def running_token_server(tmp):
    """Run the service and return the registry's `auth` configuration for it."""
    key = ec.generate_private_key(ec.SECP256R1())
    certificate = _certificate(key)
    bundle = tmp / "ca.pem"
    bundle.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    chain = [base64.b64encode(certificate.public_bytes(serialization.Encoding.DER)).decode()]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            user = None
            if header := self.headers.get("Authorization"):
                user, _, password = base64.b64decode(header.split()[1]).decode().partition(":")
                if PASSWORDS.get(user) != password:
                    self.send_response(401)
                    self.end_headers()
                    return
            claims = _claims(user, parse_qs(urlsplit(self.path).query).get("scope", []))
            token = jwt.encode(claims, key, algorithm="ES256", headers={"x5c": chain})
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"token": token, "expires_in": 300}).encode())

        def log_message(self, *args):
            """Stay quiet."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield {
            "token": {
                "realm": f"http://127.0.0.1:{server.server_port}/token",
                "service": "registry",
                "issuer": "test",
                "rootcertbundle": str(bundle),
            }
        }
    finally:
        server.shutdown()


def _claims(user, scopes):
    access = []
    for scope in scopes:
        _, repository, actions = scope.split(":")
        granted = set(actions.split(",")) & PERMISSIONS.get(user, set())
        access.append({"type": "repository", "name": repository, "actions": sorted(granted)})
    now = int(time.time())
    return {
        "iss": "test", "aud": "registry", "sub": user or "",
        "iat": now, "nbf": now - 5, "exp": now + 300, "access": access,
    }  # fmt: skip


def _certificate(key):
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "test")])
    now = datetime.datetime.now(datetime.UTC)
    day = datetime.timedelta(days=1)
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - day)
        .not_valid_after(now + day)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
