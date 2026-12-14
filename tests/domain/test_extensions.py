from pathlib import Path

from pydantic import SecretStr

from tether.domain.extensions import McpEntry, McpServer, mask_secret, mcp_spec_hash, skill_content_hash

TOKEN = "ghp_SuperSecretToken1234567890"  # noqa: S105 - fake value for the test


def github_server(token: str = TOKEN) -> McpServer:
    return McpServer(
        name="github",
        transport="stdio",
        command="npx",
        args=["-y", "@modelcontextprotocol/server-github"],
        env={"GITHUB_TOKEN": SecretStr(token)},
    )


def test_secret_values_never_appear_in_json() -> None:
    entry = McpEntry(
        agent="codex",
        profile_id="codex:~/.codex",
        scope="user",
        source=Path("/h/.codex/config.toml"),
        server=github_server(),
        spec_hash="h",
    )
    assert TOKEN not in entry.model_dump_json()
    assert TOKEN not in repr(entry)
    assert TOKEN not in str(entry.model_dump())


def test_mask_shows_only_the_last_four_characters() -> None:
    assert mask_secret(TOKEN) == "••••7890"
    assert mask_secret("short") == "••••"


def test_spec_hash_detects_any_difference_including_secrets() -> None:
    key = b"install-key"
    assert mcp_spec_hash(github_server(), key) == mcp_spec_hash(github_server(), key)
    assert mcp_spec_hash(github_server(), key) != mcp_spec_hash(github_server("other-token-value"), key)
    assert mcp_spec_hash(github_server(), key) != mcp_spec_hash(github_server(), b"another-install")


def test_spec_hash_ignores_the_name() -> None:
    renamed = github_server().model_copy(update={"name": "gh"})
    assert mcp_spec_hash(renamed, b"k") == mcp_spec_hash(github_server(), b"k")


def test_skill_hash_ignores_file_order_and_sees_content() -> None:
    files = [("SKILL.md", b"# Review"), ("scripts/run.sh", b"echo hi")]
    assert skill_content_hash(files) == skill_content_hash(list(reversed(files)))
    assert skill_content_hash(files) != skill_content_hash([("SKILL.md", b"# Review!"), files[1]])
