# Docker Hub

Step 1 of 2. Store packages in your Docker Hub account.

> [!WARNING]
> **Preview.** Docker Hub's authentication scheme is covered by our tests, but nobody has tried a real account yet. Start with a package you can afford to lose.

## 1. Make new repositories private

Every package becomes a repository, created by the first publish. **Docker Hub may create it as public**, so change the default first: in the settings of your account or organization, set the default repository privacy to **Private**.

Check how many private repositories your plan includes: you need one for each package.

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
- `ALLOW_CREATE=true` confirms that you did step 1. Without it, publishing a new package is refused.
- Set only the `*_PRIVATE` variables of the ecosystems you use. They list the names that belong to you: see [Security](../security.md).

`@acme/ui` is stored as `your-dockerhub-user/npm-acme__ui`.

## If something goes wrong

| Message | What to do |
|---|---|
| `refusing to create ...` | Do step 1, then set `ALLOW_CREATE=true` |
| `refusing to publish: the repository ... is public` | Make that repository private on Docker Hub |
| `401` on the first publish of a package | Check the token. If it is right, create the repository by hand on Docker Hub, as private, and try again |
| `IS PUBLIC` in the log | The package that was just published is exposed: make its repository private now |

Docker Hub limits how much you can pull. oci-proxy caches package metadata in memory, but downloads still count.

**Next, step 2:** [npm](../ecosystems/npm.md) · [Python](../ecosystems/python.md) · [Maven and Gradle](../ecosystems/maven.md)
