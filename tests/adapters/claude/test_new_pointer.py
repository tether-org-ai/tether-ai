"""The pointer that lists a transcript Tether.ai wrote in a Claude Desktop account (FR-SES-11)."""

import json
from datetime import UTC, datetime

from tether.adapters.claude.accounts import new_pointer

NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
STAMP = int(NOW.timestamp() * 1000)


def build(template: dict[str, object] | None) -> dict[str, object]:
    raw = new_pointer(template, local_id="local_1", cli_id="cli-1", cwd="/work/app", title="Hello", now=NOW)
    data = json.loads(raw)
    assert isinstance(data, dict)
    return data


def test_a_pointer_names_the_session_the_transcript_the_folder_the_title_and_the_time() -> None:
    data = build(None)

    assert data["sessionId"] == "local_1"
    assert data["cliSessionId"] == "cli-1"
    assert (data["cwd"], data["originCwd"]) == ("/work/app", "/work/app")
    assert data["title"] == "Hello"
    assert (data["createdAt"], data["lastActivityAt"]) == (STAMP, STAMP)
    assert data["isArchived"] is False
    assert data["priorCliSessionIds"] == []


def test_it_takes_only_the_model_and_effort_of_the_pointer_the_account_already_has() -> None:
    template = {
        "recordKind": "ccd",
        "model": "claude-sonnet-5-5",
        "effort": "high",
        "permissionMode": "auto",
        "title": "Someone else's session",
        "cliSessionId": "other",
        "remoteMcpServersConfig": [{"x": 1}],
        "prs": [1],
        "isArchived": True,
        "priorCliSessionIds": ["old"],
    }

    data = build(template)

    assert (data["model"], data["effort"]) == ("claude-sonnet-5-5", "high")
    assert data["permissionMode"] == "default", (
        "a session from another agent asks before it acts, whatever the account uses"
    )
    assert data["title"] == "Hello"
    assert data["cliSessionId"] == "cli-1"
    assert data["isArchived"] is False
    assert data["priorCliSessionIds"] == []
    assert not {"remoteMcpServersConfig", "prs"} & set(data)


def test_an_account_with_no_pointer_gets_the_plain_defaults() -> None:
    data = build(None)

    assert (data["recordKind"], data["permissionMode"]) == ("ccd", "default")
    assert "model" not in data
