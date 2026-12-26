"""Share a session as a `.tether` package (SDD 9.5, FR-SHR-01, FR-SHR-02, FR-SHR-07).

Building a package reads the session and a few facts about the working folder's git repository, and writes nothing to
any agent's folder, so it is not a write plan and does not go through the engine."""

import hashlib
import io
import json
import re
import subprocess
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from pydantic import ValidationError

from tether.domain.credentials import is_denied
from tether.domain.extensions import find_secret_values, mask_secret
from tether.domain.sharing import HIDDEN, MANIFEST, SESSION_FILE, PackageManifest, RepoInfo, SecretHit
from tether.domain.uir import (
    ImageBlock,
    TextBlock,
    ThinkingBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRSession,
)
from tether.domain.uir_rules import active_path, broken_links
from tether.engine.journal import new_id
from tether.services.packages import PackageError

GIT_TIMEOUT = 5
MAX_MEDIA_BYTES = 20 * 1024 * 1024
_IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"GIF87a", b"GIF89a", b"RIFF")
"""How a PNG, a JPEG, a GIF and a WebP begin. Only a file that begins like one is put in a package."""
_SCP = re.compile(r"^(?:(?P<user>[^@/\s]+)@)?(?P<host>[^:/\s]+):(?P<path>(?!//).+)$")


def remote_key(url: str) -> str:
    """`github.com/acme/billing-api` for any spelling of the same remote: scheme, user, port, `.git` and the `:`
    form removed, host lower-cased (SDD 9.5)."""
    text = url.strip()
    if "://" in text:
        parts = urlsplit(text)
        host, path = (parts.hostname or "").lower(), parts.path
    else:
        match = _SCP.match(text)
        host, path = (match["host"].lower(), match["path"]) if match else ("", text)
    path = path.strip("/").removesuffix(".git").strip("/")
    return f"{host}/{path}" if host else path


def strip_credentials(url: str) -> str:
    """The remote URL without a user name or password in its address (`git@` is kept: it is not a secret)."""
    text = url.strip()
    if "://" in text:
        parts = urlsplit(text)
        if parts.username is None and parts.password is None:
            return text
        host = parts.netloc.rsplit("@", 1)[-1]
        user = "git@" if parts.username == "git" and parts.password is None else ""
        return urlunsplit((parts.scheme, f"{user}{host}", parts.path, parts.query, parts.fragment))
    match = _SCP.match(text)
    if match and match["user"] not in (None, "git"):
        return f"{match['host']}:{match['path']}"
    return text


def _git(cwd: Path, *args: str) -> str | None:
    """One read-only git command; None when it fails. Never prompts, never takes the repository's lock, and never
    runs a program a repository's own config names: the folder may be a clone someone else made, and `core.fsmonitor`,
    hooks and the pager would run code from it."""
    try:
        done = subprocess.run(  # noqa: S603 - fixed arguments, no shell
            [  # noqa: S607
                "git",
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=false",
                "-c",
                "core.hooksPath=/dev/null",
                "-c",
                "core.pager=cat",
                "-c",
                "protocol.ext.allow=never",
                "-C",
                str(cwd),
                *args,
            ],
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT,
            check=False,
            env={"PATH": "/usr/local/bin:/usr/bin:/bin", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"},
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def repo_info(cwd: Path | None) -> RepoInfo | None:
    """The remote, branch, commit and whether there were uncommitted changes, when `cwd` is in a git repository."""
    if cwd is None or not cwd.is_dir():
        return None
    commit = _git(cwd, "rev-parse", "HEAD")
    remote = _git(cwd, "remote", "get-url", "origin")
    if commit is None or remote is None:
        return None
    # `status` compares files with the index, which can run the clean filters a repository's config names. It runs only
    # here, in the folder the session itself ran in (a folder the person works in with git every day), and never in a
    # clone found by looking around (`clones.commit_state`).
    status = _git(cwd, "status", "--porcelain")
    return RepoInfo(
        remote_url=strip_credentials(remote),
        remote_key=remote_key(remote),
        branch=_git(cwd, "branch", "--show-current") or None,
        commit=commit,
        dirty=bool(status),
    )


def git_user_name(cwd: Path | None) -> str | None:
    return _git(cwd or Path.cwd(), "config", "user.name") or None


def _fields(*names: str) -> dict[str, Any]:
    return {name: {} for name in names}


_KEPT_IN_RECORDS: dict[str, Any] = {
    # Claude Code
    **_fields("uuid", "parentUuid", "logicalParentUuid", "leafUuid", "sourceToolAssistantUUID", "sourceToolUseID"),
    **_fields("sessionId", "type", "subtype", "timestamp"),
    "message": {**_fields("id", "type", "role"), "content": _fields("type", "id", "tool_use_id")},
    # Codex
    "payload": {
        **_fields("id", "type", "role", "call_id", "thread_id", "turn_id", "root_turn_id"),
        **{part: _fields("type") for part in ("content", "output", "summary")},
        "item": _fields("id", "type"),
        "replacement_history": {**_fields("id", "type", "role", "call_id"), "content": _fields("type")},
    },
}
"""The fields of an agent's own record that make it a record of that session: its ids, its kind, its time. The agent
writes them, nobody types in them, and a session is rebuilt from them in the same agent."""
_KEPT_IN_SESSION: dict[str, Any] = {
    **_fields("uir_version", "id", "created_at", "updated_at"),
    "source": _fields("agent", "native_id"),
    "messages": {
        **_fields("id", "parent_id", "role", "timestamp"),
        "blocks": {**_fields("type", "call_id"), "output": _fields("type")},
        "native": {**_fields("format"), "data": _KEPT_IN_RECORDS},
    },
    "passthrough": {**_fields("format"), "data": _KEPT_IN_RECORDS},
}
"""The fields that hold the session together. Hiding a value never changes them, whatever the value is: one text in
place of many ids gives many messages the same id, and the conversation falls apart (found sharing a real Codex
session). Each is named by its exact place, so a tool input that has a field called `id` is hidden like any other."""


def _is_kept(name: str, value: Any, kept: dict[str, Any]) -> bool:
    return isinstance(value, str) and name in kept and not kept[name]


def _strings(value: Any, kept: dict[str, Any] | None = None) -> list[str]:
    """Every text in the structure, without the fields that are `kept`."""
    kept = kept or {}
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() if not _is_kept(k, v, kept) for s in _strings(v, kept.get(k))]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v, kept)]
    return []


def media_file(path_text: str) -> tuple[Path, bytes] | None:
    """The image an `ImageBlock.path` names, when it is safe to put in a package: the path as it really is (links
    followed) is not a credential file, the file is of a size a picture has, and its first bytes are an image's. A
    path in a session is data from the session, not something to trust: it may name any file on the computer."""
    try:
        path = Path(path_text).resolve()
        if not path.is_file() or is_denied(path) or path.stat().st_size > MAX_MEDIA_BYTES:
            return None
        data = path.read_bytes()
    except (OSError, ValueError, RuntimeError):
        return None
    if not data.startswith(_IMAGE_MAGIC) or (data.startswith(b"RIFF") and data[8:12] != b"WEBP"):
        return None
    return path, data


def media_paths(session: UIRSession) -> list[str]:
    """The files the package would embed, for the share dialog to list."""
    found = [
        str(found[0])
        for block in (b for m in session.messages for b in m.blocks)
        if isinstance(block, ImageBlock) and block.path and (found := media_file(block.path))
    ]
    return list(dict.fromkeys(found))


def _hit_id(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:12]


def find_secrets(session: UIRSession) -> tuple[list[SecretHit], dict[str, str]]:
    """What looks like a secret anywhere in what the package would carry (FR-SHR-07): the text, thinking, tool inputs
    and tool outputs first, then the agent's own records, the title and the folder, which carry more than the blocks
    show. Each value is returned by its hit id so that hiding can find it; the values are not part of the hits. The
    fields that hold a record together are not looked at: they are never hidden, so listing one would promise that."""
    hits: dict[str, SecretHit] = {}
    values: dict[str, str] = {}

    def note(text: str, message_id: str, where: Any, *, only_new: bool = False) -> None:
        for value in find_secret_values(text):
            key = _hit_id(value)
            seen = hits.get(key)
            if seen and only_new:
                continue
            values[key] = value
            hits[key] = (
                seen.model_copy(update={"occurrences": seen.occurrences + 1})
                if seen
                else SecretHit(id=key, message_id=message_id, where=where, occurrences=1, shown=mask_secret(value))
            )

    for message in session.messages:
        for block in message.blocks:
            if isinstance(block, TextBlock):
                note(block.text, message.id, "text")
            elif isinstance(block, ThinkingBlock):
                note(block.text, message.id, "thinking")
            elif isinstance(block, ToolCallBlock):
                for text in _strings(block.input):
                    note(text, message.id, "tool input")
            elif isinstance(block, ToolResultBlock):
                output = block.output
                texts = [output] if isinstance(output, str) else [b.text for b in output if isinstance(b, TextBlock)]
                for text in texts:
                    note(text, message.id, "tool output")
    for message in session.messages:
        if message.native is not None:
            for text in _strings(message.native.data, _KEPT_IN_RECORDS):
                note(text, message.id, "record", only_new=True)
    for record in session.passthrough:
        for text in _strings(record.data, _KEPT_IN_RECORDS):
            note(text, "", "record", only_new=True)
    for text in (session.title or "", session.cwd or ""):
        note(text, "", "record", only_new=True)
    return list(hits.values()), values


def _redact(value: Any, hidden: list[str], kept: dict[str, Any] | None = None) -> Any:
    """`value` with every hidden secret, wherever it sits in the structure, replaced, except in the `kept` fields."""
    kept = kept or {}
    if isinstance(value, str):
        for secret in hidden:
            value = value.replace(secret, HIDDEN)
        return value
    if isinstance(value, dict):
        return {k: v if _is_kept(k, v, kept) else _redact(v, hidden, kept.get(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact(v, hidden, kept) for v in value]
    return value


_IDENTITY_KEYS = frozenset(
    {
        "account",
        "accountUuid",
        "creator_account_id",
        "creator_user_id",
        "displayName",
        "emailAddress",
        "organizationName",
        "organizationUuid",
        "ownerAccountUuid",
        "ownerOrganizationUuid",
        "owner_account_id",
        "userEmail",
    }
)
"""Where Claude Code and Codex note, in their own records, whose account a session ran in."""


_EMAIL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+")
_FOLDER_KEY = re.compile(r"(?:cwd|dir|directory|path|root)s?$", re.IGNORECASE)
_WORD = re.compile(r"""[^\s"'`=,;:()<>\[\]{}]+(?:://[^\s"'`]+)?""")


def _identities(value: Any) -> set[str]:
    """What the fields about the account say, wherever they are in an agent's records."""
    if isinstance(value, dict):
        own = {v for k, v in value.items() if k in _IDENTITY_KEYS and isinstance(v, str)}
        return own | {i for v in value.values() for i in _identities(v)}
    if isinstance(value, list):
        return {i for v in value for i in _identities(v)}
    return set()


def _unnamed(value: Any) -> Any:
    """`value` without the fields that say whose account it is. Older versions of the agents write none, so a session
    without them opens as those do."""
    if isinstance(value, dict):
        return {k: _unnamed(v) for k, v in value.items() if k not in _IDENTITY_KEYS or isinstance(v, (dict, list))}
    if isinstance(value, list):
        return [_unnamed(v) for v in value]
    return value


def _hide_ids(value: Any, ids: list[str], key: str = "") -> Any:
    """Every account id hidden, except in the name of a folder: a field that holds one, or a path inside a text."""
    if isinstance(value, str):
        if not any(i in value for i in ids) or (_FOLDER_KEY.search(key) and value.startswith(("/", "~"))):
            return value
        return _WORD.sub(lambda m: m[0] if m[0].startswith(("/", "~/")) else _redact(m[0], ids), value)
    if isinstance(value, dict):
        return {_redact(k, ids): _hide_ids(v, ids, k) for k, v in value.items()}
    if isinstance(value, list):
        return [_hide_ids(v, ids, key) for v in value]
    return value


def _without_account(document: dict[str, Any]) -> dict[str, Any]:
    """The session without whose account it ran in: the package says who shares it, and nothing else. The fields that
    say so are left out of the agent's own records. The addresses and ids in them are hidden wherever else those
    records repeat them, since nobody sees them when sharing. What was said in the conversation is kept, and so are
    folder names: Claude Desktop puts account ids in the names of its workspaces, and the session needs its folder."""
    records = [*document["passthrough"], *(m["native"] for m in document["messages"] if m.get("native"))]
    account = document.get("account") or {}
    said = _identities(records) | {v for k in ("account_uuid", "org_uuid", "email") if (v := account.get(k))}
    # `userEmail` is a sentence in Claude Code's records ("The user's email address is ...")
    whole = {text for text in said if "@" in text and not re.search(r"\s", text)}
    emails = sorted(whole | {e for text in said for e in _EMAIL.findall(text)}, key=len, reverse=True)
    ids = sorted((i for i in said if len(i) >= 16 and "@" not in i and " " not in i), key=len, reverse=True)
    for message in document["messages"]:
        if message.get("native"):  # it holds what was said, where an address may have been typed on purpose
            message["native"] = _unnamed(message["native"])
    records = _hide_ids(_redact(_unnamed(document["passthrough"]), emails), ids)
    return {**document, "account": None, "passthrough": records}


def _counts(session: UIRSession) -> dict[str, int]:
    blocks = [b for m in session.messages for b in m.blocks]
    return {
        "messages": len(session.messages),
        "tool_calls": sum(isinstance(b, ToolCallBlock) for b in blocks),
        "images": sum(isinstance(b, ImageBlock) for b in blocks),
    }


def _check_links(session: UIRSession, body: bytes) -> None:
    """Refuse a package that would lose part of the conversation: `body` is read back the way the person who opens it
    will, and has to lead to as many messages as the session does here. The import refuses the same ones."""
    try:
        written = UIRSession.model_validate_json(body)
    except ValidationError as error:
        raise PackageError(
            "This session cannot be shared: with the values hidden, nobody could open the package. No package was made."
        ) from error
    if broken_links(written) or len(active_path(written)) != len(active_path(session)):
        raise PackageError(
            "This session cannot be shared: the links between its messages are broken, so whoever adds it to an agent "
            "would lose part of the conversation. No package was made."
        )


@dataclass(frozen=True)
class Package:
    content: bytes
    manifest: PackageManifest


def build_package(
    session: UIRSession,
    *,
    shared_by: str,
    note: str | None = None,
    hide: list[str] | None = None,
    repo: RepoInfo | None = None,
    now: datetime | None = None,
    agent_version: str | None = None,
) -> Package:
    """The package as a zip: the manifest first, then the session with every hidden value replaced, then any media.

    `hide` are the secret values to replace (not their ids). A value in the session that is not listed stays, and so do
    the fields that hold the session together (`_KEPT_IN_SESSION`). Raises `PackageError` instead of making a package
    that would lose messages."""
    now = now or datetime.now(UTC)
    hidden = sorted({h for h in hide or [] if h}, key=len, reverse=True)
    media: dict[str, bytes] = {}
    document = session.model_dump(mode="json")
    for message in document["messages"]:
        for block in message["blocks"]:
            if block.get("type") == "image" and block.get("path"):
                found = media_file(block["path"])
                if found is not None:
                    path, data = found
                    extension = path.suffix.lower() if re.fullmatch(r"\.[a-z0-9]{1,8}", path.suffix.lower()) else ""
                    name = f"media/{hashlib.sha256(data).hexdigest()}{extension}"
                    media[name] = data
                    block["path"] = name
                else:
                    block["path"] = None
    document = _redact(_without_account(document), hidden, _KEPT_IN_SESSION)
    body = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode()
    _check_links(session, body)
    files = {SESSION_FILE: body, **media}
    manifest = PackageManifest(
        uir_version=session.uir_version,
        package_id=new_id(now),
        shared_by=shared_by,
        shared_at=now,
        note=note or None,
        source=session.source.model_copy(
            update={"paths": [], "agent_version": agent_version or session.source.agent_version}
        ),
        title=_redact(session.title, hidden),
        cwd=_redact(session.cwd, hidden),
        repo=repo,
        counts=_counts(session),
        redactions=len(hidden),
        files={name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    )
    out = io.BytesIO()
    stamp = (now.year if now.year >= 1980 else 1980, now.month, now.day, now.hour, now.minute, now.second)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in [(MANIFEST, manifest.model_dump_json(indent=2).encode()), *files.items()]:
            info = zipfile.ZipInfo(name, stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)
    return Package(content=out.getvalue(), manifest=manifest)
