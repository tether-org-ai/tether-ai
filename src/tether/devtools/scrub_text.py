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
import secrets
from dataclasses import dataclass, field

SECRET_KEY = re.compile(
    r"(api[_-]?key|private[_-]?key|secret[_-]?key|access[_-]?key|encryption[_-]?key|token|secret|passw|auth|cookie"
    r"|credential|bearer|signature|salt|webhook)",
    re.IGNORECASE,
)
# A field whose name ends in Key (turnAttributionKey, sortKey, apiKey): redacted whole, so no random-looking filler
# is left under a name that secret scanners rightly distrust. A plain "key" column is a key *name*, handled apart.
KEY_SUFFIX = re.compile(r"([a-z0-9]Key|_key)$")
SECRET_VALUE = re.compile(
    r"^(sk-[A-Za-z0-9_-]{16,}|sk_(live|test)_[A-Za-z0-9]{10,}|rk_(live|test)_[A-Za-z0-9]{10,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|glpat-[A-Za-z0-9_-]{16,}"
    r"|xox[abpre]-[A-Za-z0-9-]+|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}|npm_[A-Za-z0-9]{30,}|hf_[A-Za-z0-9]{30,}"
    r"|Bearer\s+\S+|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)$"
)
SECRET_ANYWHERE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,}"
    r"|xox[abpre]-[A-Za-z0-9-]+|hooks\.slack\.com/services/\S+|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)"
)
URL_USERINFO = re.compile(r"(?P<scheme>[a-z][a-z0-9+.-]*://)[^/\s:@]+(:[^/\s@]*)?@", re.IGNORECASE)
TOKENISH = re.compile(r"^[A-Za-z0-9+/=_-]{20,}$")
UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
UUID_ANYWHERE = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HEX_HASH = re.compile(r"^[0-9a-f]{32}$|^[0-9a-f]{40}$|^[0-9a-f]{64}$")
SEMVER = re.compile(r"^v?\d+\.\d+(\.\d+)?([-+][0-9A-Za-z.-]+)?$")
ISO_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$")
MODEL_KEYS = {"model", "modelId", "model_id", "requestedModel", "advisorModel"}
ENUM_VALUE = re.compile(r"[A-Za-z][A-Za-z_-]{0,23}")  # words only: no digits, so no token-like values pass
MODEL_NAME = re.compile(r"^(claude|gpt|o\d|gemini|grok|codex|opus|sonnet|haiku|composer|auto)[A-Za-z0-9._:/-]{0,40}$")
API_ID = re.compile(
    r"^(?P<prefix>(?:srvtoolu|toolu|msg|req|call|resp|fc|rs|chatcmpl|run|thread|ses)[_-])(?P<tail>[A-Za-z0-9]{8,64})(?P<end>_\d{1,4})?$"
)
MIGRATION = re.compile(r"^\d{14}_[a-z0-9_-]{3,80}$")
"""The name of a database migration (OpenCode's `migration.id`), which adapters read as the version of the schema."""
PREFIXED_UUID = re.compile(
    r"^(?P<prefix>[A-Za-z]{1,12}[_-])(?P<uuid>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})$"
)
ID_VALUE = re.compile(r"^(?P<prefix>[A-Za-z]{2,5}_)(?P<rest>[A-Za-z0-9]{6,40})$")
# Field names whose short values are structure the parsers depend on. Anything else is treated as prose.
STRUCTURAL_KEYS = re.compile(
    r"^(type|role|subtype|kind|status|state|mode|event|level|format|source|originator|entrypoint|stop_reason|"
    r"recordKind|permissionMode|userType|surface|transport|scope|effort|speed|service_tier|object|phase|"
    r"outcome|idle_outcome|finish|vcs|version|cli_version|app_version|agent_version|uir_version)$"
)
KNOWN_TOOLS = {
    "Bash", "Read", "Write", "Edit", "MultiEdit", "Glob", "Grep", "LS", "Task", "TodoWrite", "WebFetch", "WebSearch",
    "NotebookEdit", "shell", "local_shell", "apply_patch", "read_file", "write_file", "edit_file", "run_terminal_cmd",
    "list_dir", "grep_search", "codebase_search", "update_plan", "view_file", "run_command", "bash", "read", "edit",
    "write", "glob", "grep", "list", "patch", "task", "todowrite", "webfetch",
    "websearch", "question", "skill", "subagent",
}  # fmt: skip
KEEP_SEGMENTS = {
    "home", "Users", "user", "Documents", "Downloads", "Desktop", "Library", "Application Support",
    "code", "src", "tests", "docs", "projects", "sessions", "conversations", "brain", "logs",
    "share", "local", "state", "cache", "config", "User", "globalStorage", "workspaceStorage", "tmp",
    "Claude", "Cursor", "Antigravity", "OpenCode", "opencode", "Codex", "claude-code-sessions", "claude-code",
    "scratch-workspaces", "local-agent-mode-sessions", "agent-host", "antigravity", "antigravity-cli",
}  # fmt: skip
LOREM = "loremipsumdolorsitametconsecteturadipiscingelitseddoeiusmodtemporincididuntutlaboreetdoloremagnaaliqua"
REDACTED = "REDACTED"
# The markers Codex puts around the text it adds to a conversation. Adapters tell it from typed text by them, so they
# stay readable while everything between them is scrambled.
MARKERS = re.compile(
    r"(</?(?:environment_context|user_instructions|turn_aborted|user_action|subagent_notification|skill)>"
    r"|# AGENTS\.md instructions)"
)


@dataclass
class TextScrubber:
    home: str  # the real home folder, e.g. /home/alice
    salt: bytes = field(default_factory=lambda: secrets.token_bytes(32))
    """Random per run and never stored: output is consistent inside one run, and the originals can't be
    recovered by guessing and hashing. Tests pass a fixed salt."""
    avoid: tuple[str, ...] = ()
    """Words that must never appear in scrambled text (the user name, project names): filler that happens to
    spell one is altered."""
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

    def api_id(self, prefix: str, tail: str) -> str:
        """toolu_01Abc..., msg_01Xyz...: the prefix stays, the rest becomes same-length filler that is the same
        wherever the id appears, so a tool call and its result still match."""
        alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
        digest = self._digest(prefix + tail)
        stream = hashlib.shake_256(digest).digest(len(tail))
        return prefix + "".join(alphabet[b % len(alphabet)] for b in stream)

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
        parts = MARKERS.split(value)  # captured markers sit at the odd positions
        if len(parts) == 1:
            return self._scramble(value)
        return self._avoiding("".join(p if n % 2 else self._scramble(p, value) for n, p in enumerate(parts)))

    def _scramble(self, value: str, whole: str | None = None) -> str:
        seed = self._digest(whole or value)
        out = []
        for i, ch in enumerate(value):
            if ch.isalpha():
                letter = LOREM[(seed[i % len(seed)] + i) % len(LOREM)]
                out.append(letter.upper() if ch.isupper() else letter)
            elif ch.isdigit():
                out.append(str((seed[i % len(seed)] + i) % 10))
            elif ch == "@":
                out.append("+")  # scrambled text must not look like an email address
            else:
                out.append(ch)
        return self._avoiding("".join(out))

    def _avoiding(self, text: str) -> str:
        for term in (*self.avoid, self.username):
            if len(term) < 3:
                continue
            needle = term.lower()
            at = text.lower().find(needle)
            while at != -1:
                middle = at + len(needle) // 2
                text = text[:middle] + ("x" if text[middle].lower() != "x" else "z") + text[middle + 1 :]
                at = text.lower().find(needle)
        return text

    # --- dispatcher -----------------------------------------------------------------------------

    def _id(self, value: str) -> str:
        """An id such as ses_AbC123: the prefix parsers rely on stays, the rest is replaced, same length."""
        match = ID_VALUE.match(value)
        if not match:
            return self.prose(value)
        rest = match.group("rest")
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
        seed = self._digest(value)
        return match.group("prefix") + "".join(alphabet[seed[i % len(seed)] % len(alphabet)] for i in range(len(rest)))

    def _safe_to_keep(self, stripped: str, key: str) -> bool:
        """Fail closed: a value stays as it is only when it has a known, parser-relevant form."""
        if (
            SEMVER.match(stripped)
            or ISO_TIME.match(stripped)
            or (HEX_HASH.match(stripped) and re.search(r"(hash|sha|digest|checksum)", key, re.IGNORECASE))
        ):
            return True
        if key in MODEL_KEYS and MODEL_NAME.match(stripped):
            return self.username not in stripped
        if STRUCTURAL_KEYS.match(key) and ENUM_VALUE.fullmatch(stripped):
            return self.username.lower() not in stripped.lower()
        if key in {"name", "tool", "tool_name", "toolName", "function"} and stripped in KNOWN_TOOLS:
            return True
        return stripped in KNOWN_TOOLS and not key

    def text(self, value: str, key: str = "") -> str:
        """Scrub one string value. `key` is its field name, when known."""
        if not value:
            return value
        stripped = value.strip()
        if SECRET_KEY.search(key) or KEY_SUFFIX.search(key) or SECRET_VALUE.match(stripped):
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
        api = API_ID.match(stripped)
        if api:  # ids an API assigns to messages, requests and tool calls; they pair records up, so they must survive
            return self.api_id(api.group("prefix"), api.group("tail")) + (api.group("end") or "")
        prefixed = PREFIXED_UUID.match(stripped)
        if prefixed:  # local_<uuid>, agent-<uuid>: the prefix stays and the id is replaced the way a bare id is
            return prefixed.group("prefix") + self.uuid(prefixed.group("uuid"))
        if MIGRATION.match(stripped) and self.username.lower() not in stripped:
            return value
        if TOKENISH.match(stripped) and not HEX_HASH.match(stripped) and not UUID.match(stripped):
            classes = sum(bool(re.search(p, stripped)) for p in ("[a-z]", "[A-Z]", "[0-9]", "[+/=_-]"))
            if len(stripped) >= 40 or (classes >= 3 and not self._safe_to_keep(stripped, key)):
                return REDACTED
        if self._safe_to_keep(stripped, key):
            return value
        if (key.lower().endswith("id") or key.lower().endswith("_id")) and ID_VALUE.match(stripped):
            return self._id(stripped)
        cleaned = URL_USERINFO.sub(lambda m: m.group("scheme") + "user:REDACTED@", value)
        cleaned = SECRET_ANYWHERE.sub(REDACTED, cleaned)
        cleaned = EMAIL.sub(lambda m: self.email(m.group(0)), cleaned)
        return self.prose(UUID_ANYWHERE.sub(lambda m: self.uuid(m.group(0)), cleaned))
