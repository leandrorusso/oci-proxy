# Security policy

## Reporting a vulnerability

Please do not open a public issue. Use [private vulnerability reporting](https://github.com/leandrorusso/oci-proxy/security/advisories/new) instead: only the maintainers will see it.

Tell us the version, the configuration without passwords, and how to reproduce the problem. You will be credited in the fix, unless you prefer not to be.

## Supported versions

Only the latest release receives fixes.

## What to report

Anything that breaks the [security requirements](docs/design.md#security-requirements). For example, a way to:

- read or publish a package without permission in the registry;
- make a private name reach a public registry;
- overwrite a published version;
- leak credentials.

The known limitation listed there, on replicas, is not a vulnerability.
