# Security policy

## Reporting a vulnerability

Report privately through [GitHub security advisories](https://github.com/MiladMohammadi-AI/trace-eval/security/advisories/new).
Do not open a public issue. Include steps to reproduce and the affected version.
This is a volunteer project, so no response time is guaranteed.

## Supported versions

Only the latest release receives fixes.

## Scope

TraceEval is designed for one developer or a trusted team on a private network.
It has one shared access token, no user accounts and no encryption at rest.
Put a TLS proxy with authentication in front of it before exposing it to a network.
[Privacy and security](docs/privacy-security.md) describes the controls and their limits.
