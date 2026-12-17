# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | yes (local-first, loopback-only) |

## Reporting a vulnerability

Please open a **private** GitHub security advisory on
[`michaelatamuk/avatar`](https://github.com/michaelatamuk/avatar/security/advisories/new), or contact
the maintainer directly. Do not include real agent transcripts, archives, API keys or server
credentials in a public issue. Include the version, reproduction steps and impact; a minimal fixture
sequence is ideal.

## Security model in one paragraph

Avatar binds `127.0.0.1` only and trusts the local OS account. It serves a strict-CSP browser UI and
a read-only presence API over loopback, requires an explicit client header and exact Origin match
for mutations, validates every message against a bounded strict schema, renders all agent text as
text, stores runs in a local JSONL archive, and contains no approval, answer, execution or runtime
write path. Cross-origin embedding is off unless exact origins are listed in
`AVATAR_EMBED_ORIGINS`, and is read-only. See [`docs/security.md`](docs/security.md) for assets,
controls, residual risks and the verification matrix.

## Not in scope for v0.1

- Shared OS accounts or hostile local processes running as the same user.
- Remote/multi-user auth or binding outside loopback (refused).
- Protecting data from a compromised browser, extension or OS.
- Sandboxing the observed agent or model provider.
- Browser/OS speech voices that use their own network services (voice is off by default and the UI
  warns when no local voice is available).
