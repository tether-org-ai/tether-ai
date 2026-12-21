"""Find Codex homes and their account hints (docs/formats/codex.md).

A profile is one Codex home: ~/.codex, CODEX_HOME or another ~/.codex-* folder. The CLI and the desktop app share it.
The account is named from the login in `auth.json`, which is opened for that and nothing else: only the e-mail, the name
and the account id in its ID token are taken, and no token is kept. Without a usable login the account hint comes from
the newest session's metadata. `shell_snapshots/` is never opened.
"""

import base64
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from tether.adapters.codex.rollout import read_meta, rollouts
from tether.adapters.sdk.text import short_path
from tether.domain.identity import AccountInfo, Profile

AGENT = "codex"
HOME_MARKERS = ("sessions", "config.toml", "skills")


def codex_homes(home: Path, env: Mapping[str, str], extra: Iterable[Path] = ()) -> list[Path]:
    """~/.codex, ~/.codex-* with Codex content, CODEX_HOME, and settings paths."""
    found: list[Path] = []
    seen: set[Path] = set()

    def add(path: Path, *, require_marker: bool) -> None:
        if not path.is_dir():
            return
        resolved = path.resolve()
        if resolved in seen or (require_marker and not any((path / m).exists() for m in HOME_MARKERS)):
            return
        seen.add(resolved)
        found.append(path)

    add(home / ".codex", require_marker=False)
    for path in sorted(home.glob(".codex-*")):
        add(path, require_marker=True)
    if env.get("CODEX_HOME"):
        add(Path(env["CODEX_HOME"]).expanduser(), require_marker=False)
    for path in extra:
        add(path.expanduser(), require_marker=False)
    return found


def account_hint(root: Path) -> AccountInfo | None:
    """The account the newest session says created it. Codex writes the id, never a name or an email."""
    newest = sorted((path for path, _ in rollouts(root)), key=lambda p: p.name, reverse=True)
    for path in newest:
        meta = read_meta(path)
        account = meta.get("creator_account_id") if meta else None
        if isinstance(account, str) and account:
            return AccountInfo(account_uuid=account)
    return None


def _claims(token: object) -> dict[str, Any]:
    """The claims of an ID token: the middle part, base64url-encoded JSON. The signature is not checked, because the
    claims only name the account on screen; nothing is decided from them."""
    parts = token.split(".") if isinstance(token, str) else []
    if len(parts) != 3:
        return {}
    try:
        decoded = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (ValueError, UnicodeDecodeError):
        return {}
    return decoded if isinstance(decoded, dict) else {}


def account_from_login(root: Path) -> AccountInfo | None:
    """Who the home is signed in as, from `auth.json`. This is the one place the file is opened. A login with an API
    key, or one that cannot be read, names no one."""
    try:
        data = json.loads((root / "auth.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    tokens = data.get("tokens") if isinstance(data, dict) else None
    if not isinstance(tokens, dict):
        return None
    claims = _claims(tokens.get("id_token"))
    auth = claims.get("https://api.openai.com/auth")
    auth = auth if isinstance(auth, dict) else {}

    def text(value: object) -> str | None:
        return value if isinstance(value, str) and value else None

    info = AccountInfo(
        account_uuid=text(tokens.get("account_id")) or text(auth.get("chatgpt_account_id")),
        email=text(claims.get("email")),
        display_name=text(claims.get("name")),
    )
    return info if any(info.model_dump().values()) else None


def account_of(root: Path) -> AccountInfo | None:
    """The login's account, else the hint from the sessions. The login wins for the name; the id is the same one the
    sessions record, so sessions still resolve to this profile."""
    login, hint = account_from_login(root), account_hint(root)
    if login is None:
        return hint
    return login.model_copy(update={"account_uuid": login.account_uuid or (hint.account_uuid if hint else None)})


def find_profiles(home: Path, env: Mapping[str, str], extra: Iterable[tuple[Path, str | None]] = ()) -> list[Profile]:
    listed = list(extra)
    labels = {path.expanduser().resolve(): label for path, label in listed}
    return [
        Profile(
            id=f"{AGENT}:{short_path(root, home)}",
            agent=AGENT,
            kind="config-dir",
            root=root,
            label=labels.get(root.resolve()),
            account=account_of(root),
        )
        for root in codex_homes(home, env, [path for path, _ in listed])
    ]
