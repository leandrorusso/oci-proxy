# Maven and Gradle

Step 2 of 2. You need a running oci-proxy: [self-hosted registry](../registries/self-hosted.md) or [Docker Hub](../registries/docker-hub.md).

## On oci-proxy

Declare your groups as private, written as `group:artifact`:

```bash
MAVEN_PRIVATE='com.acme:*,com.acme.*:*'
```

You usually need both patterns: the first is the group `com.acme`, the second its subgroups, such as `com.acme.web`.

The user and password (or token) are those of your Docker registry.

## Maven

In `~/.m2/settings.xml`:

```xml
<settings>
  <servers>
    <server>
      <id>oci-proxy</id>
      <username>alice</username>
      <password>${env.OCI_PROXY_PASSWORD}</password>
    </server>
  </servers>
  <mirrors>
    <mirror>
      <id>oci-proxy</id>
      <mirrorOf>*</mirrorOf>
      <url>http://localhost:8080/maven/</url>
    </mirror>
  </mirrors>
</settings>
```

All packages now go through oci-proxy, which redirects public ones to Maven Central. If you also use other public repositories, exclude their ids: `<mirrorOf>*,!their-id</mirrorOf>`.

To publish, add this to the `pom.xml` of the library, with the same `id`:

```xml
<distributionManagement>
  <repository>
    <id>oci-proxy</id>
    <url>http://localhost:8080/maven/</url>
  </repository>
</distributionManagement>
```

```bash
export OCI_PROXY_PASSWORD='a-password'
mvn deploy
```

## Gradle

In `~/.gradle/gradle.properties`:

```properties
ociProxyUsername=alice
ociProxyPassword=a-password
```

In `build.gradle`, to install:

```groovy
repositories {
    maven {
        name = "ociProxy"
        url = uri("http://localhost:8080/maven/")
        credentials(PasswordCredentials)
        allowInsecureProtocol = true // Only for plain HTTP
    }
}
```

To publish, add:

```groovy
plugins {
    id "java-library"
    id "maven-publish"
}

publishing {
    publications {
        library(MavenPublication) { from components.java }
    }
    repositories {
        maven {
            name = "ociProxy"
            url = uri("http://localhost:8080/maven/")
            credentials(PasswordCredentials)
            allowInsecureProtocol = true // Only for plain HTTP
        }
    }
}
```

```bash
gradle publish
```

## Limits

- **No SNAPSHOT versions:** published files never change. Publish release versions.
- Group and artifact need lowercase letters and digits, separated by `.`, `-` or a single `_`.
- Plugin prefixes (`mvn acme:run`) do not work for private plugins: use the full coordinates.

## If something goes wrong

| Answer | Reason |
|---|---|
| `Configuration error: MAVEN_PRIVATE` at startup | A pattern is not written as `group:artifact` |
| `401` | The password is wrong, or the `id` of the server and of the repository differ |
| `403` on deploy | The group does not match `MAVEN_PRIVATE` |
| `405` on deploy | The version is a SNAPSHOT |
| `409` on deploy | That version is already published, even partly: raise the version, or delete its tags from the registry |
