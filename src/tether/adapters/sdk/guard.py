"""The credential deny-list (SRS FR-SAFE-09, SDD 15). Every adapter read goes through check_readable().

These files hold logins, tokens or private web data. Tether.ai never opens, copies, snapshots or exports them,
whatever an adapter asks for: the SDK readers call check_readable() first and refuse.
"""

from pathlib import Path

DENIED_NAMES = frozenset(
    {
        "auth.json", ".credentials.json", "credentials.json", "credential.json", "mcp-auth.json", "oauth.json",
        "cookies", "cookies-journal", "network persistent state", "trust tokens", "transportsecurity",
        "ca-bundle.pem", "ant-did", "ant-device-registry.json", "buddy-tokens.json", "installation_id",
        "service.json",  # OpenCode: holds the local service password
    }
)  # fmt: skip
DENIED_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".netrc")
DENIED_DIRS = frozenset(
    {"local storage", "session storage", "indexeddb", "partitions", "keychains", "mcp-oauth-attempts"}
)
# Files that mix settings with a login: denied by their full tail, since a plain "config.json" is fine elsewhere.
DENIED_TAILS = (("claude", "config.json"),)


class CredentialAccessError(PermissionError):
    """An adapter tried to read a file on the credential deny-list."""


def is_denied(path: Path) -> bool:
    parts = [part.lower() for part in path.parts]
    name = parts[-1] if parts else ""
    if name in DENIED_NAMES or name.endswith(DENIED_SUFFIXES):
        return True
    if any(part in DENIED_DIRS for part in parts[:-1]):
        return True
    return any(len(parts) >= len(tail) and tuple(parts[-len(tail) :]) == tail for tail in DENIED_TAILS)


def check_readable(path: Path) -> Path:
    """Return the path when it may be read; raise CredentialAccessError when it may not.

    Symlinks are resolved first, so a link can't be used to reach a denied file.
    """
    for candidate in (path, path.resolve()):
        if is_denied(candidate):
            raise CredentialAccessError(f"{candidate.name} holds credentials and is never read")
    return path
