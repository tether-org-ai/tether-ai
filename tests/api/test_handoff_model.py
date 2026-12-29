"""A model writes the brief: nothing leaves the computer before the person said yes to exactly that (FR-SES-12)."""

from collections.abc import Iterator
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.test_transfer import CLAUDE_SESSIONS, both, key_of
from tests.engine.test_snapshot import tree
from tests.model_server import ModelServer, model_server
from tether.domain.handoff import BRIEF_LIMIT, INSTRUCTIONS
from tether.index.repo import Repo
from tether.infra.settings import HandoffSettings

__all__ = ["both"]
KEY = "planted" * 3


@pytest.fixture
def server(both: Api, monkeypatch: pytest.MonkeyPatch) -> Iterator[ModelServer]:
    monkeypatch.setenv("TEST_MODEL_KEY", KEY)
    with model_server() as found:
        both.services.settings.handoff = HandoffSettings(
            summariser="model", model="m-1", api_key_env="TEST_MODEL_KEY", base_url=found.url
        )
        yield found


def post(api: Api, end: str = "", **body: Any) -> Any:
    return api.client.post(f"/api/sessions/{key_of(api, CLAUDE_SESSIONS[0])}/handoff{end}", json=body)


def sent(server: ModelServer) -> str:
    ((_, _, body),) = server.requests
    return str(body["messages"][0]["content"])


def test_it_is_off_until_a_model_is_set_up(both: Api) -> None:
    assert post(both).json()["model"] is None
    assert post(both, "/model/check").json()["code"] == "UNSUPPORTED"
    assert post(both, "/model", confirm="0" * 64).json()["code"] == "UNSUPPORTED"


def test_the_check_names_the_destination_and_the_size_and_sends_nothing(both: Api, server: ModelServer) -> None:
    assert post(both).json()["model"] == {"url": server.url, "model": "m-1", "problem": None}
    check = post(both, "/model/check").json()
    assert (check["url"], check["model"], check["provider"]) == (server.url, "m-1", "Anthropic")
    assert (check["is_local"], check["is_encrypted"], check["left_out"]) == (True, False, 0)
    assert server.requests == []

    before = tree(both.home)
    answer = post(both, "/model", confirm=check["confirm"])

    assert answer.status_code == 200, answer.text
    assert answer.json()["text"].startswith("# Handoff")
    assert server.text in answer.json()["text"]
    assert len(sent(server)) + len(INSTRUCTIONS) == check["characters"]
    assert tree(both.home) == before
    assert answer.json()["problem"] is None
    assert KEY not in post(both, "/model/check").text + answer.text


@pytest.mark.parametrize("confirm", [None, "", "yes", "0" * 64])
def test_nothing_is_sent_without_the_yes_to_this_request(both: Api, server: ModelServer, confirm: str | None) -> None:
    answer = post(both, "/model", **({} if confirm is None else {"confirm": confirm}))
    assert answer.status_code in (409, 422)
    assert server.requests == []


def test_a_yes_is_for_one_text_one_provider_and_one_state_of_the_session(both: Api, server: ModelServer) -> None:
    confirm = post(both, "/model/check").json()["confirm"]
    settings = both.services.settings

    assert post(both, "/model", confirm=confirm, hide_texts=["Rco tmepta"]).json()["code"] == "HASH_CONFLICT"
    settings.handoff = settings.handoff.model_copy(update={"model": "m-2"})
    assert post(both, "/model", confirm=confirm).json()["code"] == "HASH_CONFLICT"
    settings.handoff = settings.handoff.model_copy(update={"model": "m-1"})
    path = next(both.home.rglob(f"{CLAUDE_SESSIONS[0]}.jsonl"))
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[: len(lines) // 2]) + "\n")
    scanner = both.services.new_scanner()
    scanner.scan_all()
    scanner.conn.close()
    assert post(both, "/model", confirm=confirm).json()["code"] == "HASH_CONFLICT"
    assert server.requests == []


def test_a_text_to_hide_is_counted_and_not_sent(both: Api, server: ModelServer) -> None:
    with both.services.index() as conn:
        meta = Repo(conn).get_session(key_of(both, CLAUDE_SESSIONS[0]))
    assert meta is not None
    assert meta.cwd is not None
    secret, folder = "Rco tmepta ecmssep", str(meta.cwd)
    hide = [secret, folder, "not in there at all"]
    plain = post(both, "/model/check").json()

    check = post(both, "/model/check", hide_texts=hide).json()

    assert [bool(count["conversation"]) for count in check["found"]] == [True, True, False]
    assert check["confirm"] != plain["confirm"]
    assert post(both, "/model", confirm=check["confirm"], hide_texts=hide).status_code == 200
    assert secret not in sent(server)
    assert folder not in sent(server)
    assert "[hidden by sharer]" in sent(server)


def test_a_long_session_is_cut_to_the_limit_and_says_so(both: Api, server: ModelServer) -> None:
    both.services.settings.handoff.max_input_chars = len(INSTRUCTIONS) + 600
    check = post(both, "/model/check").json()
    assert check["left_out"] > 0
    assert check["characters"] <= len(INSTRUCTIONS) + 600
    post(both, "/model", confirm=check["confirm"])
    assert f"({check['left_out']} messages are left out here)" in sent(server)


def test_an_answer_is_never_longer_than_a_brief(both: Api, server: ModelServer) -> None:
    server.text = "word " * 5000
    confirm = post(both, "/model/check").json()["confirm"]
    assert len(post(both, "/model", confirm=confirm).json()["text"]) <= BRIEF_LIMIT


def test_a_read_only_server_sends_nothing_and_a_missing_key_is_said_early(
    both: Api, server: ModelServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    confirm = post(both, "/model/check").json()["confirm"]
    both.services.settings.read_only = True
    assert post(both, "/model", confirm=confirm).json()["code"] == "READ_ONLY_MODE"
    both.services.settings.read_only = False
    monkeypatch.delenv("TEST_MODEL_KEY")
    assert "TEST_MODEL_KEY is not set" in post(both).json()["model"]["problem"]
    assert "TEST_MODEL_KEY is not set" in post(both, "/model/check").json()["detail"]
    assert server.requests == []


@pytest.mark.parametrize(
    ("goes_wrong", "said"),
    [
        ({"delay_s": 2}, "did not finish within 1 seconds"),
        ({"stop": "refusal"}, "declined"),
        ({"status": 401}, "did not accept the key in TEST_MODEL_KEY"),
        ({"status": 529}, "try again later"),
        ({"breaks": True}, ""),
    ],
)
def test_a_model_that_writes_nothing_leaves_the_brief_of_the_rules_and_says_so(
    both: Api, server: ModelServer, goes_wrong: dict[str, Any], said: str
) -> None:
    both.services.settings.handoff.timeout_seconds = 1
    rules = post(both).json()["text"]
    confirm = post(both, "/model/check").json()["confirm"]
    for name, value in goes_wrong.items():
        setattr(server, name, value)

    answer = post(both, "/model", confirm=confirm)

    assert answer.status_code == 200
    assert answer.json()["text"] == rules
    assert said in answer.json()["problem"]
    assert KEY not in answer.text
    assert len(server.requests) == 1
