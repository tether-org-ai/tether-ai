"""The credential deny-list (SRS FR-SAFE-09, SDD 15).

These files hold logins, tokens or private web data. Tether.ai never copies, snapshots, logs, exports or shares them,
whatever an adapter or a plan asks for. The only reader is account detection, which opens a login file to learn who is
signed in and keeps nothing but the e-mail, name and ids (`account_from_login` of the Codex, Cursor CLI and Antigravity
adapters).
"""

from pathlib import Path

DENIED_NAMES = frozenset(
    {
        "auth.json", ".credentials.json", "credentials.json", "credential.json", "mcp-auth.json", "oauth.json",
        "cookies", "cookies-journal", "network persistent state", "trust tokens", "transportsecurity",
        "ca-bundle.pem", "ant-did", "ant-device-registry.json", "buddy-tokens.json", "installation_id",
        "service.json",  # OpenCode: holds the local service password
        "plugin-secrets.json",  # Antigravity
    }
)  # fmt: skip
DENIED_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".netrc")
DENIED_DIRS = frozenset(
    {"local storage", "session storage", "indexeddb", "partitions", "keychains", "mcp-oauth-attempts"}
)
# Files that mix settings with a login: denied by their full tail, since a plain "config.json" is fine elsewhere.
DENIED_TAILS = (("claude", "config.json"),)
# Whole folders, named by where they are: Antigravity's Electron data and its keyring scope, and the files its running
# engine writes, which carry a token.
DENIED_TREES = (
    (".config", "antigravity"),
    ("application support", "antigravity"),
    ("roaming", "antigravity"),
    (".gemini", "antigravity", "daemon"),
    (".gemini", "antigravity-cli", "daemon"),
)


class CredentialAccessError(PermissionError):
    """An adapter tried to read a file on the credential deny-list."""


def is_denied(path: Path) -> bool:
    parts = [part.lower() for part in path.parts]
    name = parts[-1] if parts else ""
    if name in DENIED_NAMES or name.endswith(DENIED_SUFFIXES):
        return True
    if any(part in DENIED_DIRS for part in parts[:-1]):
        return True
    folders = parts[:-1]
    if any(tuple(folders[i : i + len(tree)]) == tree for tree in DENIED_TREES for i in range(len(folders))):
        return True
    return any(len(parts) >= len(tail) and tuple(parts[-len(tail) :]) == tail for tail in DENIED_TAILS)
