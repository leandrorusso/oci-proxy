"""The available ecosystems. Adding one means adding a line here."""

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.ecosystems.maven import Maven
from oci_proxy.ecosystems.npm import Npm
from oci_proxy.ecosystems.pypi import Pypi

ECOSYSTEMS: tuple[type[Ecosystem], ...] = (Npm, Pypi, Maven)
