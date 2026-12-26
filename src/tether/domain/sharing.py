"""What a `.tether` package says about the session it holds (SDD 9.5, FR-SHR-01, FR-SHR-02)."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints

from tether.domain.base import Model
from tether.domain.uir import UIRSource

MANIFEST = "manifest.json"
SESSION_FILE = "session.uir.json"
HIDDEN = "[hidden by sharer]"
"""What a text that the sharer chose to hide is replaced with."""
MAX_HIDDEN_TEXTS = 200
HiddenText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=10_000)]
"""A text to hide. One or two letters are in nearly every word, so hiding them would leave nothing to read."""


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


class TextCount(Model):
    """How often a text the sharer typed is in what the package would carry (FR-SHR-07)."""

    conversation: int = 0
    """In what the viewer shows: messages, thinking, tool input and output, and the title."""
    records: int = 0
    """In the data behind it: the agent's own records, which repeat the conversation, the folder and the repository."""
    left: int = 0
    """In ids, names of fields, numbers and pictures, where it stays, because the session would break without them."""
