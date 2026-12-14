"""Anonymise strings from real agent files so they can be committed as test fixtures (SDD 17.2).

Every decision is deterministic: the same input always gives the same output,
so ids that refer to each other still match after scrubbing.

- Secrets (by field name or by shape) become "REDACTED".
- UUIDs become other UUIDs, emails become userN@example.com, the home folder
  becomes /home/user and private folder names become dirN.
- Short identifier-like values (types, roles, tool and model names, versions,
  timestamps, hashes) are kept, because the parsers depend on them.
- Everything else is prose: each letter and digit is replaced, keeping the
  length, case, punctuation, spaces and line breaks.
"""

import hashlib
import hmac
import re
from dataclasses import dataclass, field

SECRET_KEY = re.compile(r"(key|token|secret|passw|auth|cookie|credential|bearer|signature)", re.IGNORECASE)
SECRET_VALUE = re.compile(
    r"^(sk-[A-Za-z0-9_-]{16,}|sk-ant-[A-Za-z0-9_-]+|gh[pousr]_[A-Za-z0-9]{20,}|xox[abpr]-[A-Za-z0-9-]+"
    r"|AKIA[0-9A-Z]{16}|Bearer\s+\S+|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)$"
)
HIGH_ENTROPY = re.compile(r"^[A-Za-z0-9+/=_-]{40,}$")
UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
UUID_ANYWHERE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
IDENTIFIER = re.compile(r"^[A-Za-z0-9_.:+@/-]{1,64}$")
HEX_HASH = re.compile(r"^[0-9a-f]{40}$|^[0-9a-f]{64}$")
KEEP_SEGMENTS = {
    "home", "Users", "user", "Documents", "Downloads", "Desktop", "Library", "Application Support",
    "code", "src", "tests", "docs", "projects", "sessions", "conversations", "brain", "logs",
    "share", "local", "state", "cache", "config", "User", "globalStorage", "workspaceStorage", "tmp",
}  # fmt: skip
LOREM = "loremipsumdolorsitametconsecteturadipiscingelitseddoeiusmodtemporincididuntutlaboreetdoloremagnaaliqua"
REDACTED = "REDACTED"


@dataclass
class TextScrubber:
    home: str  # the real home folder, e.g. /home/alice
    salt: bytes = b"tether-fixtures"
    _emails: dict[str, str] = field(default_factory=dict)
    _segments: dict[str, str] = field(default_factory=dict)

    @property
    def username(self) -> str:
        return self.home.rstrip("/").rsplit("/", 1)[-1]

    # --- single kinds ---------------------------------------------------------------------------

    def _digest(self, value: str) -> bytes:
        return hmac.new(self.salt, value.encode(), hashlib.sha256).digest()

    def uuid(self, value: str) -> str:
        h = self._digest(value.lower()).hex()
        out = f"{h[:8]}-{h[8:12]}-4{h[13:16]}-a{h[17:20]}-{h[20:32]}"
        return out.upper() if value.isupper() else out

    def email(self, value: str) -> str:
        key = value.lower()
        if key not in self._emails:
            self._emails[key] = f"user{len(self._emails) + 1}@example.com"
        return self._emails[key]

    def segment(self, name: str) -> str:
        """A folder or file name inside a path: dot folders and common names stay, private ones are renamed."""
        if not name or name.startswith(".") or name in KEEP_SEGMENTS or UUID.match(name):
            return self.uuid(name) if UUID.match(name) else name
        stem, dot, ext = name.rpartition(".")
        base, suffix = (stem, f".{ext}") if dot and stem and len(ext) <= 8 else (name, "")
        if base not in self._segments:
            self._segments[base] = f"dir{len(self._segments) + 1}"
        return self._segments[base] + suffix

    def path(self, value: str) -> str:
        home = self.home.rstrip("/")
        rest = value
        prefix = ""
        if rest.startswith(home):
            prefix, rest = "/home/user", rest[len(home) :]
        elif rest.startswith("~"):
            prefix, rest = "~", rest[1:]
        parts = [self.segment(part) for part in rest.split("/")]
        return prefix + "/".join(parts)

    def encoded_folder(self, value: str) -> str:
        """Claude's project folder names (/home/alice/code/app -> -home-alice-code-app)."""
        encoded_home = self.home.rstrip("/").replace("/", "-").replace(".", "-")
        rest = value[len(encoded_home) :] if value.startswith(encoded_home) else value
        return "-home-user-" + self._digest(rest).hex()[:10] if rest else "-home-user"

    def prose(self, value: str) -> str:
        seed = self._digest(value)
        out = []
        for i, ch in enumerate(value):
            if ch.isalpha():
                letter = LOREM[(seed[i % len(seed)] + i) % len(LOREM)]
                out.append(letter.upper() if ch.isupper() else letter)
            elif ch.isdigit():
                out.append(str((seed[i % len(seed)] + i) % 10))
            else:
                out.append(ch)
        return "".join(out)

    # --- dispatcher -----------------------------------------------------------------------------

    def text(self, value: str, key: str = "") -> str:
        """Scrub one string value. `key` is its field name, when known."""
        if not value:
            return value
        stripped = value.strip()
        if (
            SECRET_KEY.search(key)
            or SECRET_VALUE.match(stripped)
            or (HIGH_ENTROPY.match(stripped) and not HEX_HASH.match(stripped))
        ):
            return REDACTED
        if UUID.match(stripped):
            return self.uuid(stripped)
        if EMAIL.fullmatch(stripped):
            return self.email(stripped)
        encoded_home = self.home.rstrip("/").replace("/", "-").replace(".", "-")
        if stripped.startswith(encoded_home):
            return self.encoded_folder(stripped)
        if " " not in stripped and (stripped.startswith(("/", "~/")) or self.home in stripped):
            return self.path(stripped)
        if IDENTIFIER.match(stripped) and self.username not in stripped and not EMAIL.search(stripped):
            return value
        return self.prose(UUID_ANYWHERE.sub(lambda m: self.uuid(m.group(0)), value))
