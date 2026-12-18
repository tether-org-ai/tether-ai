"""Scrub a whole folder of agent files into a fixture folder, then check nothing private is left."""

import json
import re
import shutil
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path

from tether.devtools.scrub_json import scrub_json_text, scrub_jsonl_text
from tether.devtools.scrub_sqlite import SqliteReport, scrub_sqlite
from tether.devtools.scrub_text import TextScrubber

# Files that are credentials or private web data are never copied, whatever their content.
NEVER_COPY = re.compile(
    r"(^|/)(auth\.json|\.credentials\.json|credentials?\.json|Cookies(-journal)?|Local Storage|Session Storage|"
    r"IndexedDB|Network Persistent State|Trust Tokens|TransportSecurity|\.key|mcp-auth\.json|"
    r"ca-bundle\.pem|installation_id|machine_?id|device[-_]registry\.json|ant-did)(/|$)|\.key$|\.pem$|\.lock$",
    re.IGNORECASE,
)
SQLITE_MAGIC = b"SQLite format 3\x00"
MAX_BYTES = 20 * 1024 * 1024
TEXT_SUFFIXES = {".md", ".txt", ".toml", ".yaml", ".yml", ".log", ".pbtxt"}


@dataclass
class TreeReport:
    copied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # "path: reason"
    sqlite: dict[str, SqliteReport] = field(default_factory=dict)
    leftovers: list[str] = field(default_factory=list)


KEEP_NAMES = {
    "settings.json", "settings.local.json", "config.toml", "config.json", "history.jsonl", "session_index.jsonl",
    "state.vscdb", "storage.json", "workspace.json", "opencode.db", "opencode.json", "opencode.jsonc", "service.json",
    "conversation_summaries.db", "transcript.jsonl", "meta.json", "session.sqlite", "SKILL.md", "mcp.json",
    "mcp_config.json", "mcp_servers.json", "claude_desktop_config.json", "archived-sessions.idx",
    "scheduled-tasks.json",
    "installed_plugins.json", "known_marketplaces.json", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "workflows.json",
    "hooks.json", "rules.json", "plugin.json", "version.json", "agent-host-version.json", "active_sessions.json",
    "external_agent_session_imports.json", "app_storage.json", "window_state.json", "frecency.jsonl", "model.json",
    "prompt-history.jsonl", "codex.db", "conversation-search.db", "data.sqlite",
    "skills",  # the folder adapters list skills from; the skill folders inside it are still renamed
}  # fmt: skip
UUID_IN_NAME = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
UUID_NAME = re.compile(
    r"^(?P<prefix>((rollout|agent|local|deleted|session|conversation)[_-])?)(?P<stamp>[0-9T:.-]*)"
    r"(?P<uuid>[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
    r"(?P<ext>\.(jsonl|json|db|sqlite|md|pb))?$"
)


DATE_PART = re.compile(r"(19|20)\d\d|0[1-9]|[12]\d|3[01]")
"""A year, month or day folder, as Codex files its sessions (sessions/2026/12/13/)."""


def _target_name(scrubber: TextScrubber, name: str) -> str:
    """Keep the file and folder names adapters look for; replace ids, project folders and private names."""
    if name in {".", ".."} or name in KEEP_NAMES or DATE_PART.fullmatch(name):
        return name
    encoded_home = scrubber.home.rstrip("/").replace("/", "-").replace(".", "-")
    if name.startswith(encoded_home):
        return scrubber.encoded_folder(name)
    named = UUID_NAME.match(name)
    if named:  # a known prefix, a timestamp, an id and a known extension: only the id is replaced
        return (
            named.group("prefix")
            + named.group("stamp")
            + scrubber.uuid(named.group("uuid"))
            + (named.group("ext") or "")
        )
    if UUID_IN_NAME.fullmatch(name):
        return scrubber.uuid(name)
    if UUID_IN_NAME.search(name):  # anything else around an id may be private: hash the whole name
        return scrubber.segment(UUID_IN_NAME.sub(lambda m: scrubber.uuid(m.group(0)), name))
    return scrubber.segment(name)


SMALL_TEXT_BYTES = 256 * 1024


def _is_text(path: Path) -> bool:
    try:
        path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _scrub_unknown_text(text: str, scrubber: TextScrubber) -> str:
    """Small files with no known type (tombstones, index files): JSON when it parses, otherwise plain text."""
    try:
        return scrub_json_text(text, scrubber)
    except ValueError:
        return scrubber.prose(text)


FRONT_LINE = re.compile(r"^(?P<key>[A-Za-z_][A-Za-z0-9_-]*):(?P<space>\s*)(?P<value>.*)$")


def _scrub_markdown(text: str, scrubber: TextScrubber) -> str:
    """Markdown: the keys of a YAML front matter stay (skills are read through them), every value and the body don't."""
    lines = text.splitlines(keepends=True)
    if lines and lines[0].strip() == "---":
        for end in range(1, len(lines)):
            if lines[end].strip() == "---":
                head = []
                for line in lines[1:end]:
                    match = FRONT_LINE.match(line.rstrip("\r\n"))
                    ending = line[len(line.rstrip("\r\n")) :]
                    if match and match.group("value"):
                        value = scrubber.text(match.group("value"), match.group("key"))
                        head.append(f"{match.group('key')}:{match.group('space')}{value}{ending}")
                    else:
                        head.append(scrubber.prose(line) if not match else line)
                return "---\n" + "".join(head) + "---\n" + scrubber.prose("".join(lines[end + 1 :]))
    return scrubber.prose(text)


def scrub_tree(
    source: Path,
    target: Path,
    scrubber: TextScrubber,
    extra_terms: list[str] | None = None,
    key_words: frozenset[str] = frozenset(),
    keep_failed: bool = False,
) -> TreeReport:
    report = TreeReport()
    scrubber.avoid = tuple({*scrubber.avoid, *(extra_terms or [])})
    if target.exists() and any(target.iterdir()):
        raise FileExistsError(f"{target} is not empty")
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.rglob("*")):
        rel = path.relative_to(source)
        rel_text = rel.as_posix()
        if path.is_symlink():
            report.skipped.append(f"{rel_text}: symbolic link")
            continue
        if path.is_dir():
            continue
        if NEVER_COPY.search(rel_text):
            report.skipped.append(f"{rel_text}: credential or private web data")
            continue
        if path.stat().st_size > MAX_BYTES:
            report.skipped.append(f"{rel_text}: larger than {MAX_BYTES // (1024 * 1024)} MB")
            continue
        out = target.joinpath(*(_target_name(scrubber, part) for part in rel.parts))
        out.parent.mkdir(parents=True, exist_ok=True)
        with path.open("rb") as handle:
            head = handle.read(16)
        suffix = path.suffix.lower()
        try:
            if head == SQLITE_MAGIC:
                report.sqlite[rel_text] = scrub_sqlite(path, out, scrubber, key_words)
            elif suffix == ".jsonl":
                out.write_text(scrub_jsonl_text(path.read_text(encoding="utf-8"), scrubber), encoding="utf-8")
            elif suffix == ".json":
                out.write_text(scrub_json_text(path.read_text(encoding="utf-8"), scrubber), encoding="utf-8")
            elif suffix == ".md":
                out.write_text(_scrub_markdown(path.read_text(encoding="utf-8"), scrubber), encoding="utf-8")
            elif suffix in TEXT_SUFFIXES:
                out.write_text(scrubber.prose(path.read_text(encoding="utf-8")), encoding="utf-8")
            elif path.stat().st_size <= SMALL_TEXT_BYTES and _is_text(path):
                out.write_text(_scrub_unknown_text(path.read_text(encoding="utf-8"), scrubber), encoding="utf-8")
            else:
                report.skipped.append(f"{rel_text}: unknown file type {suffix or '(none)'}")
                continue
        except (UnicodeDecodeError, ValueError, sqlite3.DatabaseError) as exc:
            report.skipped.append(f"{rel_text}: could not be scrubbed ({type(exc).__name__})")
            if out.exists():
                out.unlink()
            continue
        report.copied.append(rel_text)
    report.leftovers = find_leftovers(target, scrubber, extra_terms)
    if report.leftovers and not keep_failed:
        shutil.rmtree(target)
    return report


def leftover_terms(scrubber: TextScrubber, extra: list[str]) -> list[str]:
    terms = [scrubber.home, scrubber.username, scrubber.home.replace("/", "-").replace(".", "-"), *extra]
    return sorted({t for t in terms if t and len(t) >= 3})


def _variants(term: str) -> list[bytes]:
    """The ways a term can sit in a file: UTF-8, UTF-16 either way, and JSON-escaped (slashes as \\/)."""
    forms = {term, term.replace("/", "\\/")}
    out: list[bytes] = []
    for form in forms:
        low = form.lower()
        out += [low.encode("utf-8"), low.encode("utf-16-le"), low.encode("utf-16-be")]
    return out


def find_leftovers(folder: Path, scrubber: TextScrubber, extra: list[str] | None = None) -> list[str]:
    """Search every file (and file name) for the user name, the home folder, emails that aren't example.com
    and anything in `extra`, in UTF-8, UTF-16 and JSON-escaped forms. Returns "path: term" lines; empty means clean."""
    terms = leftover_terms(scrubber, extra or [])
    email = re.compile(rb"[A-Za-z0-9._%+-]+@(?!example\.com(?![A-Za-z0-9.-]))[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    email16 = re.compile("[A-Za-z0-9._%+-]+@(?!example\\.com(?![A-Za-z0-9.-]))[A-Za-z0-9.-]+\\.[A-Za-z]{2,}")
    found: list[str] = []
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder).as_posix()
        for term in terms:
            if term.lower() in rel.lower():
                found.append(f"{rel}: name contains {term!r}")
        if not path.is_file():
            continue
        data = path.read_bytes()
        lowered = data.lower()
        for term in terms:
            if any(variant in lowered for variant in _variants(term)):
                found.append(f"{rel}: contains {term!r}")
        if email.search(data) or any(
            email16.search(data[offset:].decode(enc, "ignore"))
            for enc in ("utf-16-le", "utf-16-be")
            for offset in (0, 1)
        ):
            found.append(f"{rel}: contains an email address")
    return found


def report_json(report: TreeReport) -> str:
    return json.dumps(
        {
            "copied": len(report.copied),
            "skipped": report.skipped,
            "sqlite": {
                name: {"emptied_tables": r.emptied_tables, "zeroed_blobs": r.zeroed_blobs}
                for name, r in report.sqlite.items()
            },
            "leftovers": report.leftovers,
        },
        indent=2,
    )
