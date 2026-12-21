import base64
import json
import os
from pathlib import Path

from tests.adapters.codex.rollouts import SESSION, Rollout
from tether.adapters.codex.adapter import Adapter
from tether.domain.identity import Profile

OTHER = "01a27f55-c4ac-7f20-b0b9-cfb366aea4a3"


def adapter_for(home: Path, **env: str) -> Adapter:
    return Adapter(home=home, env=env)


def age(path: Path, seconds: float = 3600) -> None:
    stamp = path.stat().st_mtime - seconds
    os.utime(path, (stamp, stamp))


def only_profile(adapter: Adapter) -> Profile:
    (profile,) = adapter.detect()
    return profile


def test_homes_are_found_with_their_account_hint(tmp_path: Path) -> None:
    Rollout(tmp_path / ".codex").user("hi")
    (tmp_path / ".codex-work").mkdir()
    (tmp_path / ".codex-work" / "config.toml").write_text("", encoding="utf-8")
    (tmp_path / ".codex-empty").mkdir()
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()

    profiles = adapter_for(tmp_path, CODEX_HOME=str(elsewhere)).detect()

    assert [p.id for p in profiles] == ["codex:~/.codex", "codex:~/.codex-work", "codex:~/elsewhere"]
    assert profiles[0].account
    assert profiles[0].account.account_uuid == "acc-1"
    assert profiles[1].account is None


def test_no_codex_home_means_no_profile(tmp_path: Path) -> None:
    assert adapter_for(tmp_path).detect() == []


def _jwt(claims: dict[str, object]) -> str:
    """A token shaped like the login's: the claims are the middle part, base64url without padding."""

    def part(value: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256'})}.{part(claims)}.not-a-real-signature"


def _login(root: Path, **tokens: object) -> None:
    (root / "auth.json").write_text(
        json.dumps({"auth_mode": "chatgpt", "OPENAI_API_KEY": None, "tokens": tokens}), encoding="utf-8"
    )


def test_the_login_names_the_account_by_email_name_and_id(tmp_path: Path) -> None:
    root = tmp_path / ".codex"
    Rollout(root).user("hi")
    _login(
        root,
        id_token=_jwt(
            {
                "email": "dev@example.test",
                "name": "Dev Person",
                "https://api.openai.com/auth": {"chatgpt_account_id": "acc-login", "chatgpt_plan_type": "plus"},
            }
        ),
        access_token="secret-access-token",
        refresh_token="secret-refresh-token",
        account_id="acc-login",
    )

    profile = only_profile(adapter_for(tmp_path))

    assert profile.account is not None
    assert (profile.account.email, profile.account.display_name) == ("dev@example.test", "Dev Person")
    assert profile.account.account_uuid == "acc-login"
    shown = profile.model_dump_json()
    assert "secret-access-token" not in shown
    assert "secret-refresh-token" not in shown
    assert "not-a-real-signature" not in shown


def test_a_login_without_a_readable_token_leaves_the_hint_from_the_sessions(tmp_path: Path) -> None:
    root = tmp_path / ".codex"
    Rollout(root).user("hi")
    for broken in ("{not json", json.dumps({"tokens": {"id_token": "no-dots"}}), json.dumps({"tokens": "x"})):
        (root / "auth.json").write_text(broken, encoding="utf-8")

        profile = only_profile(adapter_for(tmp_path))

        assert profile.account is not None
        assert profile.account.account_uuid == "acc-1"
        assert profile.account.email is None


def test_an_api_key_login_has_no_account_to_show(tmp_path: Path) -> None:
    root = tmp_path / ".codex"
    Rollout(root).user("hi")
    (root / "auth.json").write_text(
        json.dumps({"auth_mode": "apikey", "OPENAI_API_KEY": "sk-secret"}), encoding="utf-8"
    )

    profile = only_profile(adapter_for(tmp_path))

    assert profile.account is not None
    assert profile.account.email is None
    assert "sk-secret" not in profile.model_dump_json()


def test_sessions_are_listed_from_rollouts(tmp_path: Path) -> None:
    root = tmp_path / ".codex"
    age(Rollout(root).user("Fix the   login\nbug please").reply("ok").path)
    age(Rollout(root, OTHER, folder="archived_sessions", originator="codex_work_desktop").user("old").path)
    (root / "session_index.jsonl").write_text(
        f'{{"id": "{OTHER}", "thread_name": "first name"}}\n{{"id": "{OTHER}", "thread_name": "Renamed"}}\n',
        encoding="utf-8",
    )

    adapter = adapter_for(tmp_path)
    by_id = {m.ref.native_id: m for m in adapter.list_sessions(only_profile(adapter))}

    assert by_id[SESSION].title == "Fix the login bug please"
    assert by_id[SESSION].message_count == 2
    assert by_id[SESSION].surfaces == ["cli"]
    assert by_id[SESSION].cwd == Path("/work/app")
    assert not by_id[SESSION].archived
    assert not by_id[SESSION].live
    assert by_id[OTHER].title == "Renamed"
    assert by_id[OTHER].archived
    assert by_id[OTHER].surfaces == ["desktop"]


def test_empty_and_subagent_threads_are_not_sessions(tmp_path: Path) -> None:
    root = tmp_path / ".codex"
    Rollout(root).injected("developer", "<tools>x</tools>")
    Rollout(root, OTHER, thread_source="subagent").user("sub-task")

    adapter = adapter_for(tmp_path)

    assert list(adapter.list_sessions(only_profile(adapter))) == []


def test_a_rollout_just_written_is_live(tmp_path: Path) -> None:
    rollout = Rollout(tmp_path / ".codex").user("hi")
    adapter = adapter_for(tmp_path)
    profile = only_profile(adapter)

    assert adapter.is_live(profile)
    age(rollout.path)
    assert not adapter.is_live(profile)


def test_resume_command_names_the_home_when_it_is_not_the_default(tmp_path: Path) -> None:
    Rollout(tmp_path / ".codex").user("hi")
    Rollout(tmp_path / ".codex-work").user("hi")
    adapter = adapter_for(tmp_path)

    commands = [adapter.resume_command(m.ref) for p in adapter.detect() for m in adapter.list_sessions(p)]

    assert commands == [f"codex resume {SESSION}", f"CODEX_HOME={tmp_path / '.codex-work'} codex resume {SESSION}"]
