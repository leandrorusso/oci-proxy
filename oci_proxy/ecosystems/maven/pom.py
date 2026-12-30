"""Reads POM files without trusting them. The only module that knows defusedxml."""

from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring

from oci_proxy.core.errors import InvalidUpload


def check_pom(content: bytes, group: str, artifact: str, version: str) -> None:
    """Raise unless the POM declares these coordinates."""
    try:
        project = fromstring(content)
    except (ParseError, DefusedXmlException, ValueError, LookupError) as error:
        raise InvalidUpload("the POM is not valid XML") from error

    # Group and version may be inherited from the parent.
    fields = _children(project)
    inherited = _children(fields["parent"]) if "parent" in fields else {}
    for key, expected in (("groupId", group), ("artifactId", artifact), ("version", version)):
        element = fields.get(key)
        if element is None and key != "artifactId":
            element = inherited.get(key)
        declared = (element.text or "").strip() if element is not None else ""
        # A property such as ${revision} has a value only during the build.
        if declared != expected and "${" not in declared:
            raise InvalidUpload(f"the POM declares {key} {declared!r}, the path {expected!r}")


def _children(element: Element) -> dict[str, Element]:
    """Return the children by name, without the XML namespace."""
    return {str(child.tag).rpartition("}")[2]: child for child in element}
