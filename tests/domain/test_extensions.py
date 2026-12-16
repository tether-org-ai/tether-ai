from pathlib import Path

from pydantic import SecretStr

from tether.domain.extensions import (
    McpEntry,
    McpServer,
    looks_secret,
    mask_args,
    mask_secret,
    mask_url,
    mcp_spec_hash,
    skill_content_hash,
)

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


def test_arguments_that_carry_secrets_are_masked_and_the_rest_is_left_alone() -> None:
    args = [
        "-y",
        "@scope/server",
        "--token",
        "abcdef1234567890",  # gitleaks:allow
        "--api-key=abcdef1234567890",  # gitleaks:allow
        "DB_PASSWORD=hunter2hunter2",  # gitleaks:allow
        "--port=8080",
        "--root=/home/user/code",
        "sk-abcdefghijklmnopqrstuvwx",  # gitleaks:allow
        "ghp_abcdefghijklmnopqrstuvwxyz0123",  # gitleaks:allow
    ]
    assert mask_args(args) == [
        "-y",
        "@scope/server",
        "--token",
        "••••7890",
        "--api-key=••••7890",
        "DB_PASSWORD=••••ter2",
        "--port=8080",
        "--root=/home/user/code",
        "••••uvwx",
        "••••0123",
    ]


def test_a_flag_without_a_value_masks_nothing_after_it_and_odd_arguments_survive() -> None:
    assert mask_args(["--token"]) == ["--token"]
    assert mask_args([]) == []
    assert mask_args(["--secret-file", "/etc/x"]) == ["--secret-file", "••••"], (
        "the value after a secret flag is hidden"
    )


def test_urls_hide_a_password_and_secret_query_values_only() -> None:
    assert mask_url(None) is None
    assert mask_url("") == ""
    assert mask_url("https://mcp.example.com/v1/sse") == "https://mcp.example.com/v1/sse"
    assert (
        mask_url("https://user:s3cretpassword@host.example/x") == "https://user:••••word@host.example/x"
    )  # gitleaks:allow
    masked = mask_url("https://host.example/x?token=abcdefghijkl&mode=fast") or ""  # gitleaks:allow
    assert "abcdefghijkl" not in masked
    assert "mode=fast" in masked
    assert "••••ijkl" in masked


def test_long_random_tokens_are_secret_by_their_shape_and_words_are_not() -> None:
    assert looks_secret("sk-abcdefghijklmnopqrstuvwx")  # gitleaks:allow
    assert looks_secret("Zx9aQ2mP7vL4kR8tY1uN6bC3dF5gH0jW")  # gitleaks:allow
    assert not looks_secret("the-quick-brown-fox-jumps-over-the-lazy-dog")
    assert not looks_secret("/usr/local/bin/some-server")
    assert not looks_secret("npx")
