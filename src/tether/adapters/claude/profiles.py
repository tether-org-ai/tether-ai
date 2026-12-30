"""Find Claude profiles and their accounts (SDD 5.4 and 5.5).

A profile is one identity on disk: a Claude Code config folder (~/.claude, ~/.claude-work, CLAUDE_CONFIG_DIR) or one
Claude Desktop account folder (<desktop data>/claude-code-sessions/<account>/<org>). Claude Desktop run with another
model provider keeps a data folder of its own, whose account folder is a profile like the others. Accounts come from
non-secret fields only; the login files next to them are never opened.
"""

import json
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from tether.adapters.sdk.text import short_path
from tether.domain.identity import AccountInfo, Profile

AGENT = "claude"
THIRD_PARTY = "Third-party inference"
"""What the account of Claude Desktop's third-party mode is called: it signs in to no Claude account."""
CONFIG_MARKERS = ("projects", "settings.json", "skills")
UUID_NAME = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)


def desktop_data_dir(home: Path, platform: str | None = None) -> Path:
    """Where Claude Desktop keeps its data: ~/.config/Claude on Linux, Application Support on macOS."""
    if (platform or sys.platform) == "darwin":
        return home / "Library" / "Application Support" / "Claude"
    return home / ".config" / "Claude"


def third_party_data_dir(home: Path, platform: str | None = None) -> Path:
    """Where Claude Desktop keeps its data while it runs with another model provider: beside its own folder."""
    return desktop_data_dir(home, platform).with_name("Claude-3p")


def data_dir_of(profile: Profile, home: Path, platform: str | None = None) -> Path:
    """The Claude Desktop data folder a profile belongs to: <data>/claude-code-sessions/<account>/<org>."""
    return profile.root.parents[2] if profile.kind == "desktop-account" else desktop_data_dir(home, platform)


def claude_json_path(root: Path, home: Path) -> Path:
    """The default profile keeps its state next to the home folder, every other one inside its own folder."""
    return home / ".claude.json" if root == home / ".claude" else root / ".claude.json"


def config_dirs(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Path]:
    """Claude Code config folders: ~/.claude, ~/.claude-* with Claude content, CLAUDE_CONFIG_DIR, and settings paths."""
    found: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path, *, require_marker: bool) -> None:
        if not path.is_dir():
            return
        resolved = path.resolve()
        if resolved in seen or (require_marker and not any((path / m).exists() for m in CONFIG_MARKERS)):
            return
        seen.add(resolved)
        found.append(path)

    add(home / ".claude", require_marker=False)
    named = len(found)
    for path in sorted(home.glob(".claude-*")):
        add(path, require_marker=True)
    globbed = len(found)
    if env.get("CLAUDE_CONFIG_DIR"):
        add(Path(env["CLAUDE_CONFIG_DIR"]).expanduser(), require_marker=False)
    for path in extra:
        add(path.expanduser(), require_marker=False)
    return [p for i, p in enumerate(found) if not (named <= i < globbed and _only_holds_shared_history(p, found))]


def linked_history(root: Path) -> Path | None:
    """The folder `projects/` leads to when it is a link: a history that profiles share (SDD 10.4)."""
    projects = root / "projects"
    return projects.resolve() if projects.is_symlink() and projects.is_dir() else None


def _only_holds_shared_history(folder: Path, profiles: list[Path]) -> bool:
    """A folder such as `~/.claude-shared`: nothing marks it as a profile but the `projects/` that others link to."""
    projects = folder / "projects"
    if projects.is_symlink() or any((folder / marker).exists() for marker in CONFIG_MARKERS if marker != "projects"):
        return False
    return projects.resolve() in {linked_history(other) for other in profiles}


def desktop_account_dirs(data_dir: Path) -> list[tuple[str, str, Path]]:
    """(account uuid, organization uuid, folder) for every account folder Claude Desktop keeps pointers in."""
    base = data_dir / "claude-code-sessions"
    found: list[tuple[str, str, Path]] = []
    if not base.is_dir():
        return found
    for account in sorted(base.iterdir()):
        if not (account.is_dir() and UUID_NAME.match(account.name)):
            continue
        for org in sorted(account.iterdir()):
            if org.is_dir() and UUID_NAME.match(org.name):
                found.append((account.name, org.name, org))
    return found


def _read_json(path: Path) -> dict[str, Any] | None:
    for _ in range(2):  # the CLI rewrites this file often; a half-written read is retried once
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        return loaded if isinstance(loaded, dict) else None
    return None


def account_from_claude_json(path: Path) -> AccountInfo | None:
    """The signed-in account of a Claude Code profile: the non-secret fields of `oauthAccount`."""
    data = _read_json(path)
    raw = data.get("oauthAccount") if data else None
    if not isinstance(raw, dict):
        return None

    def text(key: str) -> str | None:
        value = raw.get(key)
        return value if isinstance(value, str) and value else None

    info = AccountInfo(
        account_uuid=text("accountUuid"),
        org_uuid=text("organizationUuid"),
        email=text("emailAddress"),
        display_name=text("displayName") or text("fullName"),
        org_name=text("organizationName"),
    )
    return info if any(info.model_dump().values()) else None


def known_accounts_from_claude_json(path: Path) -> dict[str, tuple[str | None, dict[str, str]]]:
    """Every account the CLI's state file has seen: account uuid -> (e-mail, {organization uuid: name}).

    The file lists them under `knownAccounts`, so a Claude Desktop account that the CLI is not signed in to still has
    an e-mail on file. Only those two fields are taken.
    """
    data = _read_json(path)
    raw = data.get("knownAccounts") if data else None
    found: dict[str, tuple[str | None, dict[str, str]]] = {}
    if not isinstance(raw, dict):
        return found
    for account_uuid, entry in raw.items():
        if not (isinstance(account_uuid, str) and isinstance(entry, dict)):
            continue
        email = entry.get("emailAddress")
        orgs = entry.get("organizations")
        found[account_uuid] = (
            email if isinstance(email, str) and email else None,
            {k: v for k, v in orgs.items() if isinstance(k, str) and isinstance(v, str) and v}
            if isinstance(orgs, dict)
            else {},
        )
    return found


def find_profiles(
    home: Path,
    env: Mapping[str, str],
    extra: Iterable[Path] = (),
    platform: str | None = None,
) -> list[Profile]:
    """Every Claude profile on this machine: config folders first, then Desktop accounts."""
    profiles: list[Profile] = []
    known: dict[str, AccountInfo] = {}  # account uuid -> account, so a Desktop account can borrow the CLI's email
    emails: dict[str, str] = {}  # the CLI's list of every account it has met: account uuid -> e-mail
    org_names: dict[tuple[str, str], str] = {}  # (account uuid, organization uuid) -> the organization's name
    for root in config_dirs(home, env, extra):
        state = claude_json_path(root, home)
        account = account_from_claude_json(state)
        if account and account.account_uuid:
            known.setdefault(account.account_uuid, account)
        if account and account.account_uuid and account.org_uuid and account.org_name:
            org_names.setdefault((account.account_uuid, account.org_uuid), account.org_name)
        for account_uuid, (email, orgs) in known_accounts_from_claude_json(state).items():
            if email:
                emails.setdefault(account_uuid, email)
            for org_uuid, name in orgs.items():
                org_names.setdefault((account_uuid, org_uuid), name)
        profiles.append(
            Profile(
                id=f"{AGENT}:{short_path(root, home)}",
                agent=AGENT,
                kind="config-dir",
                root=root,
                account=account,
            )
        )
    for account_uuid, org_uuid, folder in desktop_account_dirs(desktop_data_dir(home, platform)):
        match = known.get(account_uuid)
        profiles.append(
            Profile(
                id=f"{AGENT}:desktop/{account_uuid}/{org_uuid}",
                agent=AGENT,
                kind="desktop-account",
                root=folder,
                account=AccountInfo(
                    account_uuid=account_uuid,
                    org_uuid=org_uuid,
                    email=(match.email if match else None) or emails.get(account_uuid),
                    display_name=match.display_name if match else None,
                    org_name=org_names.get((account_uuid, org_uuid)),  # never another account's organization
                ),
            )
        )
    for account_uuid, org_uuid, folder in desktop_account_dirs(third_party_data_dir(home, platform)):
        profiles.append(
            Profile(
                id=f"{AGENT}:desktop-3p/{account_uuid}/{org_uuid}",
                agent=AGENT,
                kind="desktop-account",
                root=folder,
                account=AccountInfo(account_uuid=account_uuid, org_uuid=org_uuid, display_name=THIRD_PARTY),
            )
        )
    return profiles
