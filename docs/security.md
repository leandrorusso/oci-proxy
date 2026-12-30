# Security

## Private names

The `*_PRIVATE` variables are the most important setting. They split all names in two:

| | Install | Publish |
|---|---|---|
| **Private name** | Only from your registry. If it is missing: 404 | To your registry |
| **Any other name** | Redirected to the public registry | Refused: 403 |

This prevents *dependency confusion*, where an outsider publishes the name of your internal package in public and waits for someone to install it. A private name is never looked up in public.

It works only for the names you declare. oci-proxy lists them in the log at startup: check them there.

## Credentials

- Clients send the user and password of the Docker registry. oci-proxy forwards them to the registry and its token service, and nowhere else.
- The registry decides every access. Cached data is served only after the registry has accepted that user.
- oci-proxy stores no passwords. The npm token is the user and password in base64: treat it as a password.

## Releases

- A published file cannot be overwritten through oci-proxy. Whoever can write to the registry directly still can.
- Uploads are checked: hashes, names and versions must match what the package itself declares.

See also the full list of [security requirements](design.md#security-requirements), and how to [report a vulnerability](../SECURITY.md).
