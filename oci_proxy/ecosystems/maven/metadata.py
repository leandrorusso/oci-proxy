"""Builds maven-metadata.xml, the list of the versions of a package."""

from xml.etree.ElementTree import Element, SubElement, tostring

from oci_proxy.core.storage import Listing


def render_metadata(listing: Listing) -> bytes:
    """List the versions, oldest first. The same listing always gives the same bytes."""
    created: dict[str, str] = {}
    for artifact in sorted(listing.artifacts, key=lambda a: (a.created, a.tag)):
        created.setdefault(artifact.metadata["version"], artifact.created)
    versions = list(created)
    updated = max(artifact.created for artifact in listing.artifacts)

    group, artifact_id = listing.package.split(":")
    root = Element("metadata")
    SubElement(root, "groupId").text = group
    SubElement(root, "artifactId").text = artifact_id
    versioning = SubElement(root, "versioning")
    # By convention, the last one published.
    SubElement(versioning, "latest").text = versions[-1]
    SubElement(versioning, "release").text = versions[-1]
    listed = SubElement(versioning, "versions")
    for version in versions:
        SubElement(listed, "version").text = version
    # 2026-12-30T10:20:30.123Z -> 20261230102030
    digits = "".join(character for character in updated if character.isdigit())
    SubElement(versioning, "lastUpdated").text = digits[:14]
    return tostring(root, encoding="utf-8", xml_declaration=True)
