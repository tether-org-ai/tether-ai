"""Find Claude profiles and their accounts (SDD 5.4 and 5.5).

A profile is one identity on disk: a Claude Code config folder (~/.claude, ~/.claude-work, CLAUDE_CONFIG_DIR) or one
Claude Desktop account folder (<desktop data>/claude-code-sessions/<account>/<org>). Accounts come from
non-secret fields only; the login files next to them are never opened.
"""

import json
import re
import sys
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from tether.domain.identity import AccountInfo, Profile

AGENT = "claude"
CONFIG_MARKERS = ("projects", "settings.json", "skills")
UUID_NAME = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)


def desktop_data_dir(home: Path, platform: str | None = None) -> Path:
    """Where Claude Desktop keeps its data: ~/.config/Claude on Linux, Application Support on macOS."""
    if (platform or sys.platform) == "darwin":
        return home / "Library" / "Application Support" / "Claude"
    return home / ".config" / "Claude"


def short_path(path: Path, home: Path) -> str:
    """~/.claude-work for paths under the home folder, the full path for others."""
    try:
        return "~/" + path.relative_to(home).as_posix()
    except ValueError:
        return str(path)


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
    for path in sorted(home.glob(".claude-*")):
        add(path, require_marker=True)
    if env.get("CLAUDE_CONFIG_DIR"):
        add(Path(env["CLAUDE_CONFIG_DIR"]).expanduser(), require_marker=False)
    for path in extra:
        add(path.expanduser(), require_marker=False)
    return found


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
        display_name=text("displayName"),
    )
    return info if any(info.model_dump().values()) else None


def find_profiles(
    home: Path,
    env: Mapping[str, str],
    extra: Iterable[tuple[Path, str | None]] = (),
    platform: str | None = None,
) -> list[Profile]:
    """Every Claude profile on this machine: config folders first, then Desktop accounts."""
    labels = {path.expanduser().resolve(): label for path, label in extra}
    profiles: list[Profile] = []
    known: dict[str, AccountInfo] = {}  # account uuid -> account, so a Desktop account can borrow the CLI's email
    for root in config_dirs(home, env, [path for path, _ in extra]):
        account = account_from_claude_json(claude_json_path(root, home))
        if account and account.account_uuid:
            known.setdefault(account.account_uuid, account)
        profiles.append(
            Profile(
                id=f"{AGENT}:{short_path(root, home)}",
                agent=AGENT,
                kind="config-dir",
                root=root,
                label=labels.get(root.resolve()),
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
                    email=match.email if match else None,
                    display_name=match.display_name if match else None,
                ),
            )
        )
    return profiles
