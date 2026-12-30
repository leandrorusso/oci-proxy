"""Builds paths and POM files."""


def file_path(package, version, extension="jar", classifier=""):
    """com.corp:core, 1.0 -> com/corp/core/1.0/core-1.0.jar"""
    group, artifact = package.split(":")
    suffix = f"-{classifier}" if classifier else ""
    folder = f"{group.replace('.', '/')}/{artifact}/{version}"
    return f"{folder}/{artifact}-{version}{suffix}.{extension}"


def pom(group, artifact, version, body=""):
    """Return a minimal POM."""
    return (
        '<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>'
        f"<groupId>{group}</groupId><artifactId>{artifact}</artifactId>"
        f"<version>{version}</version>{body}</project>"
    ).encode()
