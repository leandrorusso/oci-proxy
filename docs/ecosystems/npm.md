# npm

Step 2 of 2. You need a running oci-proxy: [self-hosted registry](../registries/self-hosted.md) or [Docker Hub](../registries/docker-hub.md).

## On oci-proxy

Declare your scope as private:

```bash
NPM_PRIVATE='@acme/*'
```

Private packages must have a scope: `@acme/ui`, not `acme-ui`. Separate several patterns with commas.

## On your machine

In the `.npmrc` of the project, which you can commit:

```ini
@acme:registry=http://localhost:8080/npm/
```

In your personal `~/.npmrc`, because pnpm refuses credentials from the project:

```ini
//localhost:8080/npm/:_auth=${OCI_PROXY_AUTH}
```

`OCI_PROXY_AUTH` is the base64 of the user and password (or token) of your Docker registry. Treat it as a password:

```bash
export OCI_PROXY_AUTH=$(printf '%s' 'alice:a-password' | base64 | tr -d '\n')
```

Only `@acme` goes through oci-proxy. To use it for all packages, replace the line of the project with `registry=http://localhost:8080/npm/`: public ones are redirected to npmjs.

## Publish

```bash
npm publish
npm publish --tag beta
```

The first version of a package always gets the `latest` tag too.

## Install

```bash
npm install @acme/ui
pnpm add @acme/ui
yarn add @acme/ui
```

yarn 1 also needs `always-auth=true` in `~/.npmrc`. Later versions of yarn do not read `.npmrc` and have not been tested.

## Dist-tags

```bash
npm dist-tag add @acme/ui@1.2.0 stable
npm dist-tag ls @acme/ui
npm dist-tag rm @acme/ui stable
```

## Limits

- `npm unpublish` and `npm deprecate` are refused. Delete a version from the registry instead.
- Names need lowercase letters and digits, separated by `.`, `-` or a single `_`.
- Versions with build metadata, such as `1.0.0+build`, are refused.

## If something goes wrong

| Answer | Reason |
|---|---|
| `401` | `OCI_PROXY_AUTH` is missing or wrong |
| `403` on publish | The name does not match `NPM_PRIVATE` |
| `404` on a private package | It was never published, or you cannot read it |
| `409` | That version is already published: raise the number |
