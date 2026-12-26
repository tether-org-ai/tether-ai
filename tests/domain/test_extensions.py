from pathlib import Path

from pydantic import SecretStr

from tether.domain.extensions import (
    McpEntry,
    McpServer,
    find_secret_values,
    looks_secret,
    mask_args,
    mask_secret,
    mask_url,
    mcp_spec_hash,
    skill_content_hash,
)

TOKEN = "ghp_SuperSecretToken1234567890"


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


def test_ids_the_agents_write_are_not_secrets_but_a_random_token_still_is() -> None:
    """A UUID or a trace id is in every record, as the message id and the link to its parent; hiding it would give every
    message the same id and cut the conversation into pieces (found sharing a real Claude Code session)."""
    uuid = "3f7e2c2c-169d-4b1a-9c0e-8d5f2a1b6c47"
    trace = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"
    text = f'{{"uuid": "{uuid}", "parentUuid": "{uuid}", "traceparent": "{trace}", "sessionId": "{uuid}"}}'
    assert find_secret_values(text) == []
    token = "Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1e"  # gitleaks:allow
    assert find_secret_values(f"the key is {token}") == [token]


def test_the_ids_codex_gives_a_tool_call_its_output_and_its_command_are_not_secrets() -> None:
    """Hiding them gave many messages of a shared Codex session one id, and all but the last few were lost."""
    call = "ctc_" + "9f3c17ab60d4e285" * 3 + "0b"
    output = "ctco_01a2f0c4-7b1e-7d32-9c55-1e2f3a4b5c6d"
    command = "exec-5b0e7c1a-94d2-4f6b-8a37-c2d1e0f9b8a7"
    text = f'{{"id": "{call}"}} {{"id": "{output}"}} {{"item": {{"id": "{command}"}}}}'
    assert find_secret_values(text) == []


def test_names_and_counts_in_records_are_not_secrets_either() -> None:
    names = (
        "msg_01a28e98-fce8-7d12-aef5-7f4e28d06c03 mcp__plugin_context7_context7__resolve-library-id "
        '"cacheCreationEphemeral5mInputTokens":0 -tmp-claude-1000-s-499999938425-scratchpad-lab-proj '
        'mid-conversation-system-clear-at-2026-08-21 {"total_tokens": 12973}}}'
    )
    assert find_secret_values(names) == []
    assert find_secret_values("export API_TOKEN=correcthorsebattery") == ["correcthorsebattery"]


def test_a_secret_dressed_as_an_id_or_a_name_is_still_found() -> None:
    dressed = [
        "secret_Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1e",  # gitleaks:allow
        "api_token_" + "0123456789abcdef" * 4,  # a name that says it is a secret, with a hex value
        "3f7e2c2c-169d-4b1a-9c0e-8d5f2a1b6c47-Zk3pQ9vX2mR7tLw",  # gitleaks:allow
        "my-super-Secret-Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1e",  # gitleaks:allow
        "ctc_Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1e",  # gitleaks:allow
        "ctco_01a2f0c4-7b1e-7d32-9c55-1e2f3a4b5c6d-Zk3pQ9vX2mR7tLw",  # gitleaks:allow
        "exec-Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1e",  # gitleaks:allow
    ]
    for value in dressed:
        assert find_secret_values(f"here: {value} ."), value


def test_the_shapes_that_are_skipped_are_narrow() -> None:
    risky = [
        "zkpQvXm4RtLwYbNcHsJdFgAeUiOoPlKjHgFdSaQwErTy",  # gitleaks:allow  camel-like, with a digit inside
        "toolbox_Zk3pQ9vX2mR7tLw4Yb8NcH5sJd6FgA1eQ",  # gitleaks:allow  a prefix that is not an id's
        "abc-k3x9q2m7z8w4v6n5b1c0d9f8g7h6j5k4l3",  # gitleaks:allow  words around random pieces
        "exec-" + "9f3c17ab60d4e285" * 2,  # only a UUID follows `exec-`
        "exec_5b0e7c1a-94d2-4f6b-8a37-c2d1e0f9b8a7",  # and only after a hyphen
        "xctc_" + "9f3c17ab60d4e285" * 3,  # a longer prefix that ends like an id's
    ]
    for value in risky:
        assert find_secret_values(f"x {value} y"), value
    assert find_secret_values("password=12345678") == ["12345678"]
    named = "ctc_" + "9f3c17ab60d4e285" * 3 + "0b"
    assert find_secret_values(f"API_KEY={named}") == [named], "a value is found by its name, whatever it looks like"
