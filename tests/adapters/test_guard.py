from pathlib import Path

import pytest

from tether.adapters.sdk.guard import CredentialAccessError, check_readable, is_denied


@pytest.mark.parametrize(
    "path",
    [
        "~/.codex/auth.json",
        "~/.claude/.credentials.json",
        "~/.grok/auth.json",
        "~/.config/Claude/Cookies",
        "~/.config/Claude/Local Storage/leveldb/000003.log",
        "~/.config/Cursor/Partitions/x/Cookies",
        "~/.config/Claude/config.json",
        "~/.gemini/antigravity/some.pem",
        "~/.local/state/opencode/service.json",
        "~/.grok/agent-host/grok-mcp/mcp-auth.json",
    ],
)
def test_credential_files_are_denied(path: str) -> None:
    assert is_denied(Path(path))
    with pytest.raises(CredentialAccessError):
        check_readable(Path(path).expanduser())


@pytest.mark.parametrize(
    "path",
    [
        "~/.claude/projects/p/abc.jsonl",
        "~/.claude.json",
        "~/.codex/sessions/2026/12/14/rollout-1.jsonl",
        "~/.codex/config.toml",
        "~/.local/share/opencode/opencode.db",
        "~/.config/Cursor/User/globalStorage/state.vscdb",
        "~/project/config.json",
        "~/.gemini/antigravity/conversations/x.db",
    ],
)
def test_session_and_config_files_are_allowed(path: str) -> None:
    assert not is_denied(Path(path))


def test_a_symlink_cannot_reach_a_denied_file(tmp_path: Path) -> None:
    secret = tmp_path / "auth.json"
    secret.write_text("{}")
    link = tmp_path / "innocent.json"
    link.symlink_to(secret)
    with pytest.raises(CredentialAccessError):
        check_readable(link)
