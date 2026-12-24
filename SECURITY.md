# Security policy

Tether.ai reads private coding sessions and MCP configuration, and since v0.2 it can rewrite agent files. Security reports are taken seriously.

## Supported versions

Nothing is released yet. Once v0.1 is out, security fixes go to the latest release only.

## Reporting a vulnerability

Please **do not** report security problems in public. Use GitHub's private reporting instead:

1. Open the repository's **Security** tab.
2. Choose **Report a vulnerability**.
3. Describe the problem, the version, and the steps to reproduce it.

You can expect an acknowledgement within 7 days. Once the issue is confirmed, a fix is prepared in a private advisory and released as soon as possible, and you are credited unless you prefer otherwise.

## In scope

- The local server: authentication, the admin session, Host and Origin checks, cross-site requests and DNS rebinding.
- Reading or exposing agent credentials, MCP secrets or session content.
- The safe-write engine: writes outside the intended folders, unsafe paths in plans, or changes that can't be undone.
- Shared `.tether` packages: malformed archives and path traversal.
- The release pipeline and published artifacts.

## Out of scope

- Problems in the coding agents themselves (report those to their vendors).
- Attacks that need an account on your machine with access to your home folder.
