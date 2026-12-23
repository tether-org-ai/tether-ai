"""Profile and account detection against the scrubbed Claude fixture and small hand-built homes."""

import json
from collections.abc import Callable
from pathlib import Path

from tether.adapters.claude.adapter import Adapter
from tether.adapters.claude.profiles import (
    account_from_claude_json,
    claude_json_path,
    config_dirs,
    desktop_data_dir,
)
from tether.adapters.sdk.text import short_path

FIXTURE = "claude/2.1.339"
# The scrubber picks new ids on every run, so the CLI account is read from the fixture instead of being hard-coded.
_OAUTH = json.loads((Path(__file__).parents[2] / "fixtures/home" / FIXTURE / ".claude.json").read_text())[
    "oauthAccount"
]
ACCOUNT_A = _OAUTH["accountUuid"]
ORG_A = _OAUTH["organizationUuid"]
EMAIL_A = _OAUTH["emailAddress"]


def test_the_fixture_home_has_one_cli_profile_and_two_desktop_accounts(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home(FIXTURE)
    profiles = Adapter(home=home, env={}, platform="linux").detect()
    kinds = sorted(p.kind for p in profiles)
    assert kinds == ["config-dir", "desktop-account", "desktop-account"]
    assert profiles[0].id == "claude:~/.claude"
    assert profiles[0].root == home / ".claude"
    assert all(p.id.startswith("claude:") and p.agent == "claude" for p in profiles)


def test_the_cli_account_comes_from_non_secret_fields_of_the_account_file(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home(FIXTURE)
    cli = Adapter(home=home, env={}, platform="linux").detect()[0]
    assert cli.account is not None
    assert cli.account.account_uuid == ACCOUNT_A
    assert cli.account.org_uuid == ORG_A
    assert cli.account.email == EMAIL_A


def test_a_desktop_account_borrows_the_email_of_the_cli_account_with_the_same_uuid(
    fixture_home: Callable[..., Path],
) -> None:
    home = fixture_home(FIXTURE)
    desktop = {
        p.account.account_uuid: p
        for p in Adapter(home=home, env={}, platform="linux").detect()
        if p.kind == "desktop-account" and p.account
    }
    same = desktop[ACCOUNT_A]
    assert same.id == f"claude:desktop/{ACCOUNT_A}/{ORG_A}"
    assert same.account is not None
    assert same.account.email == EMAIL_A
    other = next(p for uuid, p in desktop.items() if uuid != ACCOUNT_A)
    assert other.account is not None
    assert other.account.email is None  # no CLI profile for this account, so nothing to borrow
    assert other.account.org_uuid


def test_profile_ids_are_stable_between_runs(fixture_home: Callable[..., Path]) -> None:
    home = fixture_home(FIXTURE)
    adapter = Adapter(home=home, env={}, platform="linux")
    assert [p.id for p in adapter.detect()] == [p.id for p in adapter.detect()]


def test_an_empty_home_has_no_profiles(isolated_home: Path) -> None:
    assert Adapter(home=isolated_home, env={}, platform="linux").detect() == []


def test_extra_config_folders_are_found_once(isolated_home: Path, tmp_path: Path) -> None:
    work = isolated_home / ".claude-work"
    (work / "projects").mkdir(parents=True)
    (work / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": "u1", "emailAddress": "a@b.c"}}))
    other = tmp_path / "elsewhere" / "claude"  # outside the home folder, so its id keeps the full path
    other.mkdir(parents=True)
    env = {"CLAUDE_CONFIG_DIR": str(work)}  # also found by the glob: still one profile
    profiles = Adapter(home=isolated_home, env=env, platform="linux", extra_profiles=[other]).detect()
    assert [p.id for p in profiles] == ["claude:~/.claude-work", f"claude:{other}"]
    assert profiles[0].account is not None
    assert profiles[0].account.email == "a@b.c"  # a custom folder keeps its state file inside itself
    assert profiles[1].account is None


def test_look_alike_folders_without_claude_content_are_skipped(isolated_home: Path) -> None:
    (isolated_home / ".claude-code-cache").mkdir()
    (isolated_home / ".claude-notes").mkdir()
    (isolated_home / ".claude-notes" / "skills").mkdir()
    ids = [p.id for p in Adapter(home=isolated_home, env={}, platform="linux").detect()]
    assert ids == ["claude:~/.claude-notes"]


def test_the_default_profile_keeps_its_state_next_to_the_home_folder(isolated_home: Path) -> None:
    assert claude_json_path(isolated_home / ".claude", isolated_home) == isolated_home / ".claude.json"
    assert claude_json_path(isolated_home / ".claude-x", isolated_home) == isolated_home / ".claude-x" / ".claude.json"


def test_desktop_data_lives_in_a_different_place_per_os(isolated_home: Path) -> None:
    assert desktop_data_dir(isolated_home, "linux") == isolated_home / ".config" / "Claude"
    assert desktop_data_dir(isolated_home, "darwin") == isolated_home / "Library" / "Application Support" / "Claude"


def test_paths_outside_the_home_folder_stay_absolute(isolated_home: Path) -> None:
    assert short_path(isolated_home / ".claude", isolated_home) == "~/.claude"
    assert short_path(Path("/srv/claude"), isolated_home) == "/srv/claude"


def test_a_broken_or_missing_account_file_gives_no_account(isolated_home: Path) -> None:
    broken = isolated_home / "a.json"
    broken.write_text("{not json")
    assert account_from_claude_json(broken) is None
    assert account_from_claude_json(isolated_home / "missing.json") is None
    broken.write_text(json.dumps({"oauthAccount": "x"}))
    assert account_from_claude_json(broken) is None
    broken.write_text(json.dumps({"oauthAccount": {"accessToken": "sk-ant-secret-value"}}))
    assert account_from_claude_json(broken) is None  # a token is not an account field, and is never copied


def test_a_missing_folder_is_not_a_profile(isolated_home: Path) -> None:
    assert config_dirs(isolated_home, {"CLAUDE_CONFIG_DIR": str(isolated_home / "nope")}) == []


ACCOUNT_B = "d0be69ba-6479-42c8-9127-149d71154ad5"
ORG_B = "0b134591-1361-4dfc-8b35-97a5b93bc24f"


def _home_with_two_desktop_accounts(home: Path) -> None:
    """The CLI is signed in as A. Desktop also has B, whom the CLI's own state file lists as a known account."""
    (home / ".claude").mkdir()
    (home / ".claude.json").write_text(
        json.dumps(
            {
                "oauthAccount": {
                    "accountUuid": ACCOUNT_A,
                    "organizationUuid": ORG_A,
                    "emailAddress": "a@example.test",
                    "displayName": "Ann",
                    "organizationName": "Ann's Org",
                    "accessToken": "sk-ant-never-copied",
                },
                "knownAccounts": {
                    ACCOUNT_B: {
                        "emailAddress": "b@example.test",
                        "organizations": {ORG_B: "Iris Org"},
                        "accessToken": "sk-ant-never-copied",
                    },
                    ACCOUNT_A: {"emailAddress": "a@example.test", "organizations": {ORG_A: "Ann's Org"}},
                },
            }
        )
    )
    sessions = home / ".config" / "Claude" / "claude-code-sessions"
    (sessions / ACCOUNT_A / ORG_A).mkdir(parents=True)
    (sessions / ACCOUNT_B / ORG_B).mkdir(parents=True)
    (sessions / ACCOUNT_B / ORG_A).mkdir(parents=True)  # the second account is also in the first one's organization


def test_a_desktop_account_the_cli_only_knows_of_still_gets_its_email_and_organization(isolated_home: Path) -> None:
    _home_with_two_desktop_accounts(isolated_home)

    profiles = {p.id.split("/", 1)[-1]: p for p in Adapter(home=isolated_home, env={}, platform="linux").detect()}

    first = profiles[f"{ACCOUNT_A}/{ORG_A}"].account
    assert first is not None
    assert (first.email, first.display_name, first.org_name) == ("a@example.test", "Ann", "Ann's Org")
    second = profiles[f"{ACCOUNT_B}/{ORG_B}"].account
    assert second is not None
    assert (second.email, second.org_name) == ("b@example.test", "Iris Org")
    assert second.display_name is None  # the CLI's state file names no one but its own account
    other_org = profiles[f"{ACCOUNT_B}/{ORG_A}"].account
    assert other_org is not None
    assert other_org.email == "b@example.test"
    assert other_org.org_name is None  # B is not known to be in Ann's organization, so it is not named after it


def test_what_is_copied_from_the_state_file_never_includes_a_token(isolated_home: Path) -> None:
    _home_with_two_desktop_accounts(isolated_home)

    profiles = Adapter(home=isolated_home, env={}, platform="linux").detect()

    assert "sk-ant-never-copied" not in "".join(p.model_dump_json() for p in profiles)


def test_an_organization_is_never_named_after_another_accounts_login(isolated_home: Path) -> None:
    """Claude Desktop may create account B's folder inside A's organization after a login switch."""
    _home_with_two_desktop_accounts(isolated_home)

    profiles = {p.id.split("/", 1)[-1]: p for p in Adapter(home=isolated_home, env={}, platform="linux").detect()}

    foreign = profiles[f"{ACCOUNT_B}/{ORG_A}"].account
    assert foreign is not None
    assert (foreign.email, foreign.org_name) == ("b@example.test", None)


def test_the_third_party_mode_of_claude_desktop_is_an_account_of_its_own(isolated_home: Path) -> None:
    """Desktop keeps the sessions run with another model provider in a data folder beside its own."""
    for app in ("Claude", "Claude-3p"):
        (isolated_home / ".config" / app / "claude-code-sessions" / ACCOUNT_A / ORG_A).mkdir(parents=True)
    adapter = Adapter(home=isolated_home, env={}, platform="linux")

    signed_in, third_party = adapter.detect()

    assert signed_in.id == f"claude:desktop/{ACCOUNT_A}/{ORG_A}"
    assert signed_in.account is not None
    assert signed_in.account.display_name is None
    assert third_party.id == f"claude:desktop-3p/{ACCOUNT_A}/{ORG_A}"
    assert third_party.kind == "desktop-account"
    assert third_party.root.is_relative_to(isolated_home / ".config" / "Claude-3p")
    assert third_party.account is not None
    assert (third_party.account.display_name, third_party.account.email) == ("Third-party inference", None)


def test_the_third_party_mode_has_its_own_mcp_servers(isolated_home: Path) -> None:
    for app in ("Claude", "Claude-3p"):
        data = isolated_home / ".config" / app
        (data / "claude-code-sessions" / ACCOUNT_A / ORG_A).mkdir(parents=True)
        (data / "claude_desktop_config.json").write_text(json.dumps({"mcpServers": {app: {"command": "x"}}}))
    adapter = Adapter(home=isolated_home, env={}, platform="linux")

    for profile, app in zip(adapter.detect(), ("Claude", "Claude-3p"), strict=True):
        config = isolated_home / ".config" / app / "claude_desktop_config.json"
        assert [e.server.name for e in adapter.read_mcp(profile)] == [app]
        assert adapter.config_sources(profile) == [config]
