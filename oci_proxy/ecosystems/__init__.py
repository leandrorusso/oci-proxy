"""The available ecosystems. Adding one means adding a line here."""

from oci_proxy.core.ecosystem import Ecosystem
from oci_proxy.ecosystems.npm import Npm

ECOSYSTEMS: tuple[type[Ecosystem], ...] = (Npm,)
