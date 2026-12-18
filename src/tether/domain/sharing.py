"""What a `.tether` package says about the session it holds (SDD 9.5, FR-SHR-01, FR-SHR-02)."""

from datetime import datetime
from typing import Literal

from pydantic import Field

from tether.domain.base import Model
from tether.domain.uir import UIRSource

MANIFEST = "manifest.json"
SESSION_FILE = "session.uir.json"
HIDDEN = "[hidden by sharer]"
"""What a secret that the sharer chose to hide is replaced with."""


class RepoInfo(Model):
    remote_url: str
    """As `.git/config` has it, with any credentials taken out."""
    remote_key: str
    """Normalised: `github.com/acme/billing-api`."""
    branch: str | None = None
    commit: str = Field(pattern=r"^[0-9a-f]{40}([0-9a-f]{24})?$")
    """A full SHA-1 or SHA-256 hash. A package is a file from outside, and this value ends up in git commands."""
    dirty: bool = False


class PackageManifest(Model):
    format: Literal[1] = 1
    uir_version: str
    package_id: str
    shared_by: str
    """A display name only, never an e-mail address unless the sharer typed one."""
    shared_at: datetime
    note: str | None = None
    source: UIRSource
    title: str | None = None
    cwd: str | None = None
    """The sharer's working directory."""
    repo: RepoInfo | None = None
    counts: dict[str, int]
    redactions: int = 0
    files: dict[str, str]
    """Archive path -> sha256, for every file but the manifest."""


class SecretHit(Model):
    """A value in the session that looks like a secret (FR-SHR-07). `value` stays on the server."""

    id: str
    """A short hash of the value: hiding it hides every place it appears."""
    message_id: str
    """The first message it appears in."""
    where: Literal["text", "tool input", "tool output", "thinking", "record"]
    occurrences: int
    shown: str
    """The value as the sharer sees it: masked."""
