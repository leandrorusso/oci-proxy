# Docker Hub

Step 1 of 2. Store packages in your Docker Hub account.

## 1. Prepare private repositories

Every package needs its own repository. Check how many private ones your plan includes.

**The safest way** is to create each repository by hand on Docker Hub, as **private**, before the first publish:

| Package | Repository to create |
|---|---|
| npm `@acme/ui` | `npm_acme_ui` |
| Python `acme-utils` | `pypi_acme-utils` |
| Maven `com.acme:core` | `maven_com-acme_core_` and a hash: publish once without `ALLOW_CREATE`, and the error shows the full name |

Otherwise the first publish creates it, and **Docker Hub may make it public**. Before relying on this, set the default repository privacy to **Private** in the settings of your account or organization.

## 2. Create an access token

In your Docker Hub account settings, create a personal access token with read and write permission. Add delete if you want to remove npm dist-tags. Clients use it as their password, together with your Docker Hub user name.

oci-proxy itself needs no credentials.

## 3. Start oci-proxy

There is no published image yet, so build it from this repository:

```bash
docker build -t oci-proxy .

docker run -d --name oci-proxy -p 127.0.0.1:8080:8080 \
  -e OCI_REGISTRY=docker.io \
  -e OCI_NAMESPACE=your-dockerhub-user \
  -e ALLOW_CREATE=true \
  -e NPM_PRIVATE='@acme/*' \
  -e PYPI_PRIVATE='acme-*' \
  -e MAVEN_PRIVATE='com.acme:*,com.acme.*:*' \
  oci-proxy
```

- `OCI_NAMESPACE` is your user or organization name.
- `ALLOW_CREATE=true` confirms that you did step 1. It is needed for the first publish of each package, even if you created the repository by hand. After that, you can remove it.
- Set only the `*_PRIVATE` variables of the ecosystems you use. They list the names that belong to you: see [Security](../security.md).

`@acme/ui` is stored as `your-dockerhub-user/npm_acme_ui`.

## If something goes wrong

| Message | What to do |
|---|---|
| `refusing to create ...` | Do step 1, then set `ALLOW_CREATE=true` |
| `refusing to publish: the repository ... is public` | Make that repository private on Docker Hub |
| `this access token does not allow the operation` | Create a token with more permissions: write to publish, delete to remove dist-tags |
| `IS PUBLIC` in the log | The package that was just published is exposed: make its repository private now |

Docker Hub limits how much you can pull. oci-proxy caches package metadata in memory, but downloads still count.

## What has been tested

With a real account, in December 2026: publishing and installing npm, Python and Maven packages in private repositories created by hand, refusing to overwrite a version, npm dist-tags, and refusing anonymous users and wrong passwords.

Not tested yet: letting the first publish create the repository, and removing a dist-tag.

**Next, step 2:** [npm](../ecosystems/npm.md) · [Python](../ecosystems/python.md) · [Maven and Gradle](../ecosystems/maven.md)
