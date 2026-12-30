"""How the contract tests talk to each ecosystem. A new one needs a class here."""

import re

from oci_proxy.core.storage import repository_name
from tests.support import maven, npm, pypi


class NpmRequests:
    public_url = "https://registry.npmjs.org"
    public_paths = ("/lodash", "/ms/-/ms-2.1.3.tgz")

    def package(self, label):
        return f"@corp/{label}"

    def repository(self, label):
        return f"npm_corp_{label}"

    def build(self, label, version, code="1"):
        return npm.tarball(self.package(label), version, code)

    def publish(self, env, package, version, content=None, **options):
        return env.publish(package, version, content=content, **options)

    def listing(self, label):
        return f"/npm/{self.package(label)}"

    def file(self, label, version):
        return f"/npm/{self.package(label)}/-/{label}-{version}.tgz"

    def versions(self, env, label):
        return list(env.request("GET", self.listing(label)).json()["versions"])


class PypiRequests:
    public_url = "https://pypi.org"
    public_paths = ("/simple/requests/", "/simple/Flask/")
    json = {"Accept": "application/vnd.pypi.simple.v1+json"}

    def package(self, label):
        return f"corp-{label}"

    def repository(self, label):
        return f"pypi_corp-{label}"

    def build(self, label, version, code="1"):
        return pypi.wheel(self.package(label), version, code)

    def publish(self, env, package, version, content=None, user="writer", base=None):
        content = content or pypi.wheel(package, version)
        form = pypi.upload_form(package, version, pypi.wheel_name(package, version), content)
        return env.request("POST", "/pypi/legacy/", user, base, **form)

    def listing(self, label):
        return f"/pypi/simple/{self.package(label)}/"

    def file(self, label, version):
        package = self.package(label)
        return f"/pypi/files/{package}/{pypi.wheel_name(package, version)}"

    def versions(self, env, label):
        return env.request("GET", self.listing(label), headers=self.json).json()["versions"]


class MavenRequests:
    public_url = "https://repo.maven.apache.org/maven2"
    public_paths = (
        "/org/slf4j/slf4j-api/maven-metadata.xml",
        "/org/slf4j/slf4j-api/2.0.0/slf4j-api-2.0.0.jar.sha1",
    )

    def package(self, label):
        return f"com.corp:{label}"

    def repository(self, label):
        return repository_name("maven", self.package(label), "com.corp", label)

    def build(self, label, version, code="1"):
        return f"{label} {version} {code}".encode()  # Any content is a valid file.

    def publish(self, env, package, version, content=None, **options):
        content = content or self.build(package, version)
        path = "/maven/" + maven.file_path(package, version)
        return env.request("PUT", path, content=content, **options)

    def listing(self, label):
        return f"/maven/com/corp/{label}/maven-metadata.xml"

    def file(self, label, version):
        return "/maven/" + maven.file_path(self.package(label), version)

    def versions(self, env, label):
        return re.findall("<version>(.*?)</version>", env.request("GET", self.listing(label)).text)


ALL = {"npm": NpmRequests(), "pypi": PypiRequests(), "maven": MavenRequests()}
