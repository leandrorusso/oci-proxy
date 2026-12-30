"""The real clients, with one repository address for private and public packages."""

import os
import shutil
import subprocess

import pytest

from tests.support.maven import pom
from tests.support.users import PASSWORDS

LIBRARY = """package com.corp; public class Lib {
    public static String name() { return org.slf4j.Logger.ROOT_LOGGER_NAME; } }"""
APP = "public class App { String name = com.corp.Lib.name(); }"
SLF4J = "org.slf4j:slf4j-api:2.0.16"


def run(*command, cwd, **env):
    result = subprocess.run(
        command, cwd=cwd, env=os.environ | env, capture_output=True, text=True, timeout=240
    )
    assert result.returncode == 0, (result.stdout + result.stderr)[-3000:]


def project(tmp, folder, source, code, files):
    source = tmp / folder / "src/main/java" / source
    source.parent.mkdir(parents=True)
    source.write_text(code)
    for name, content in files.items():
        (tmp / folder / name).write_text(content)
    return tmp / folder


@pytest.mark.skipif(not shutil.which("mvn"), reason="mvn not installed")
def test_maven(env, tmp_path):
    settings = tmp_path / "settings.xml"
    settings.write_text(
        f"<settings><servers><server><id>ours</id><username>writer</username>"
        f"<password>{PASSWORDS['writer']}</password></server></servers><mirrors><mirror>"
        f"<id>ours</id><mirrorOf>*</mirrorOf><url>{env.url}/maven/</url></mirror></mirrors></settings>"
    )
    local = tmp_path / "m2"
    # -C: stop if a checksum is wrong.
    mvn = ["mvn", "-B", "-q", "-C", "-s", str(settings), f"-Dmaven.repo.local={local}"]
    java = (
        "<properties><maven.compiler.source>17</maven.compiler.source>"
        "<maven.compiler.target>17</maven.compiler.target>"
        "<project.build.sourceEncoding>UTF-8</project.build.sourceEncoding></properties>"
    )
    deploy = (
        f"<distributionManagement><repository><id>ours</id><url>{env.url}/maven/</url>"
        "</repository></distributionManagement>"
    )

    def dependency(coordinates):
        group, artifact, version = coordinates.split(":")
        return (
            f"<dependencies><dependency><groupId>{group}</groupId><artifactId>{artifact}"
            f"</artifactId><version>{version}</version></dependency></dependencies>"
        )

    for version in ("1.0", "1.1"):
        body = java + deploy + dependency(SLF4J)
        files = {"pom.xml": pom("com.corp", "mvn-lib", version, body).decode()}
        library = project(tmp_path, f"lib-{version}", "com/corp/Lib.java", LIBRARY, files)
        run(*mvn, "deploy", cwd=library)

    # Forget what deploying left in the local repository.
    shutil.rmtree(local / "com/corp")
    # The range needs maven-metadata.xml.
    body = java + dependency("com.corp:mvn-lib:[1.0,2.0)")
    files = {"pom.xml": pom("org.example", "app", "1", body).decode()}
    run(*mvn, "compile", cwd=project(tmp_path, "app", "App.java", APP, files))
    assert (local / "com/corp/mvn-lib/1.1/mvn-lib-1.1.jar").exists()


@pytest.mark.skipif(not shutil.which("gradle"), reason="gradle not installed")
def test_gradle(env, tmp_path):
    repositories = (
        f'repositories {{ maven {{ url = uri("{env.url}/maven/"); allowInsecureProtocol = true\n'
        f'credentials {{ username = "writer"; password = "{PASSWORDS["writer"]}" }} }} }}\n'
    )
    gradle = ["gradle", "--no-daemon", "--quiet"]

    files = {
        "settings.gradle": 'rootProject.name = "gradle-lib"',
        "build.gradle": (
            'plugins { id "java-library"; id "maven-publish" }\n'
            'group = "com.corp"; version = "1.0"\n'
            f'{repositories} dependencies {{ api "{SLF4J}" }}\n'
            "publishing { publications { lib(MavenPublication) { from components.java } }\n"
            f"{repositories} }}"
        ),
    }
    library = project(tmp_path, "lib", "com/corp/Lib.java", LIBRARY, files)
    run(*gradle, "publish", cwd=library, GRADLE_USER_HOME=str(tmp_path / "home-1"))

    files = {
        "settings.gradle": 'rootProject.name = "app"',
        "build.gradle": (
            f'plugins {{ id "java" }}\n{repositories}'
            'dependencies { implementation "com.corp:gradle-lib:1.+" }'
        ),
    }
    app = project(tmp_path, "app", "App.java", APP, files)
    run(*gradle, "compileJava", cwd=app, GRADLE_USER_HOME=str(tmp_path / "home-2"))
    assert (app / "build/classes/java/main/App.class").exists()
