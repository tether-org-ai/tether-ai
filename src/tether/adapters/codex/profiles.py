"""Find Codex homes and their account hints (docs/formats/codex.md).

A profile is one Codex home: ~/.codex, CODEX_HOME or another ~/.codex-* folder. The CLI and the desktop app share it.
`auth.json` and `shell_snapshots/` are never opened; the account hint comes from the newest session's metadata.
"""

from collections.abc import Iterable, Mapping
from pathlib import Path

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
            account=account_hint(root),
        )
        for root in codex_homes(home, env, [path for path, _ in listed])
    ]
