"""The credential deny-list at the adapters' door: every read of agent data goes through check_readable(). Account
detection is the one reader that opens a login file, on its own narrow path that keeps only non-secret fields.

The list itself is in tether.domain.credentials, because the safe-write engine refuses the same files.
"""

from pathlib import Path

from tether.domain.credentials import CredentialAccessError, is_denied

__all__ = ["CredentialAccessError", "check_readable", "is_denied"]


def check_readable(path: Path) -> Path:
    """Return the path when it may be read; raise CredentialAccessError when it may not.

    Symlinks are resolved first, so a link can't be used to reach a denied file.
    """
    for candidate in (path, path.resolve()):
        if is_denied(candidate):
            raise CredentialAccessError(f"{candidate.name} holds credentials and is never read")
    return path
