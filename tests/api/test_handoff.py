"""Hand work over with a short brief: a new session that starts with it (FR-SES-12, SDD 9.3)."""

import hashlib
import shlex
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.test_transfer import CLAUDE_SESSIONS, CODEX_SESSION, all_keys, both, folder, key_of, new_sessions, wait
from tests.api.test_transfer import profile_of as folder_of
from tests.engine.test_snapshot import tree
from tether.domain.handoff import brief
from tether.domain.uir import TextBlock
from tether.domain.uir_rules import active_path
from tether.index.repo import Repo
from tether.infra.settings import HomeMap

__all__ = ["both"]
pytestmark = pytest.mark.usefixtures("gate_open")


def files(api: Api) -> dict[str, Any]:
    return {k: v for k, v in tree(api.home).items() if v[0] != "folder"}


def plan(api: Api, native: str, target: str, **params: str) -> Any:
    return api.client.post("/api/plans/handoff", json={"session": key_of(api, native), "target": target, **params})


def applied(api: Api, answer: Any) -> str:
    """The key of the session the plan made."""
    assert answer.status_code == 200, answer.text
    before = all_keys(api)
    done = wait(api, api.client.post(f"/api/plans/{answer.json()['id']}/apply"))
    assert done["status"] == "done", done
    (new,) = new_sessions(api, before)
    return str(new)


def words(api: Api, key: str) -> list[tuple[str, str]]:
    with api.services.index() as conn:
        meta = Repo(conn).get_session(key)
    assert meta is not None
    return [
        (m.role, "".join(b.text for b in m.blocks if isinstance(b, TextBlock)))
        for m in active_path(api.services.reader.read(meta))
    ]


@pytest.mark.parametrize("native", [CLAUDE_SESSIONS[0], CODEX_SESSION])
@pytest.mark.parametrize("agent", ["claude", "codex"])
def test_the_new_session_has_the_brief_as_its_one_message_and_undo_removes_it(
    both: Api, native: str, agent: str
) -> None:
    api = both
    before = files(api)
    transcript = next(api.home.rglob(f"*{native}.jsonl"))
    original = hashlib.sha256(transcript.read_bytes()).hexdigest()
    with api.services.index() as conn:
        meta = Repo(conn).get_session(key_of(api, native))
    assert meta is not None

    new = applied(api, plan(api, native, folder_of(api, agent)))

    assert words(api, new) == [("user", brief(api.services.reader.read(meta), meta.title).strip())]
    made = api.client.get(f"/api/sessions/{new}").json()
    assert (made["agent"], made["title"], made["cwd"]) == (agent, f"{meta.title} (handoff)", str(meta.cwd))
    assert hashlib.sha256(transcript.read_bytes()).hexdigest() == original
    operation = api.client.get("/api/operations").json()["operations"][0]
    assert operation["kind"] == "handoff"
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert files(api) == before


def test_the_text_and_the_folder_are_the_ones_the_person_chose(both: Api) -> None:
    api = both
    there = folder(api, "elsewhere")

    answer = plan(
        api, CLAUDE_SESSIONS[0], folder_of(api, "codex"), text="  My own words.\n\n- one  ", cwd=there, title="Next"
    )
    new = applied(api, answer)

    assert words(api, new) == [("user", "My own words.\n\n- one")]
    made = api.client.get(f"/api/sessions/{new}").json()
    assert (made["title"], made["cwd"]) == ("Next", there)
    assert any("one message, the brief" in w for w in answer.json()["warnings"])


def test_a_second_handoff_makes_a_second_session_and_leaves_an_earlier_transfer_alone(both: Api) -> None:
    api, target = both, folder_of(both, "codex")
    key = key_of(api, CLAUDE_SESSIONS[0])
    sent = applied(api, api.client.post("/api/plans/transfer", json={"session": key, "target": target}))
    said = words(api, sent)

    first = applied(api, plan(api, CLAUDE_SESSIONS[0], target, text="One"))
    second = applied(api, plan(api, CLAUDE_SESSIONS[0], target, text="Two"))

    assert len({sent, first, second}) == 3
    assert (words(api, sent), words(api, first)) == (said, [("user", "One")])


def test_a_desktop_account_lists_the_new_session(both: Api) -> None:
    api = both
    with api.services.index() as conn:
        account = conn.execute("SELECT id FROM profiles WHERE kind = 'desktop-account'").fetchone()[0]
    pointers = set(api.home.rglob("local_*.json"))

    new = applied(api, plan(api, CODEX_SESSION, account, text="Go on"))

    assert words(api, new) == [("user", "Go on")]
    assert len(set(api.home.rglob("local_*.json")) - pointers) == 1


@pytest.mark.parametrize(
    ("params", "status", "code"),
    [
        ({"text": "  "}, 422, "INVALID_REQUEST"),
        ({"cwd": "/not/there"}, 422, "FOLDER_NOT_FOUND"),
        ({"target": "claude:nowhere"}, 404, "NOT_FOUND"),
        ({"target": ""}, 422, "INVALID_REQUEST"),
    ],
)
def test_what_cannot_be_done_is_refused_with_its_reason(
    both: Api, params: dict[str, str], status: int, code: str
) -> None:
    answer = both.client.post(
        "/api/plans/handoff",
        json={"session": key_of(both, CLAUDE_SESSIONS[0]), "target": folder_of(both, "claude"), **params},
    )
    assert (answer.status_code, answer.json()["code"]) == (status, code)


def to_file(api: Api, cwd: str, **params: str) -> Any:
    return api.client.post(
        "/api/plans/handoff",
        json={"session": key_of(api, CLAUDE_SESSIONS[0]), "output": "file", "cwd": cwd, "text": "Go on", **params},
    )


def finished(api: Api, answer: Any) -> str:
    """The id of the change once it is applied."""
    assert answer.status_code == 200, answer.text
    done = wait(api, api.client.post(f"/api/plans/{answer.json()['id']}/apply"))
    assert done["status"] == "done", done
    return str(done["result"]["operation_id"])


def undo(api: Api, operation: str) -> None:
    assert wait(api, api.client.post(f"/api/operations/{operation}/undo", json={}))["status"] == "done"


def test_the_brief_is_written_to_a_file_in_the_project_and_undo_takes_it_away(both: Api) -> None:
    api = both
    file = Path(folder(api, "project")) / "HANDOFF.md"
    before = files(api)

    answer = to_file(api, str(file.parent))
    assert not file.exists(), "a plan writes nothing"
    operation = finished(api, answer)

    assert file.read_text() == "Go on\n"
    (item,) = answer.json()["preview"]
    assert (item["path"], item["change"]) == (str(file), "create")
    assert "+Go on" in item["diff"]
    assert {k: v for k, v in files(api).items() if "HANDOFF" not in str(k)} == before
    undo(api, operation)
    assert files(api) == before


def test_a_file_that_is_there_is_shown_as_a_diff_and_undo_brings_it_back(both: Api) -> None:
    api = both
    file = Path(folder(api, "project")) / "HANDOFF.md"
    file.write_text("My own notes\nkept\n")

    answer = to_file(api, str(file.parent), text="Go on\nkept")
    (item,) = answer.json()["preview"]
    assert item["change"] == "change"
    assert {"-My own notes", "+Go on", " kept"} <= set(item["diff"].splitlines())
    operation = finished(api, answer)
    assert file.read_text() == "Go on\nkept\n"
    undo(api, operation)
    assert file.read_text() == "My own notes\nkept\n"

    stale = to_file(api, str(file.parent))
    file.write_text("Changed since\n")
    refused = api.client.post(f"/api/plans/{stale.json()['id']}/apply")
    assert (refused.status_code, refused.json()["code"]) == (409, "HASH_CONFLICT")
    assert file.read_text() == "Changed since\n"


def test_a_link_out_of_the_project_is_not_followed(both: Api, tmp_path: Path) -> None:
    outside = tmp_path / "outside.md"
    outside.write_text("Not yours\n")
    project = Path(folder(both, "project"))
    (project / "HANDOFF.md").symlink_to(outside)

    answer = to_file(both, str(project))

    assert answer.json()["code"] == "PATH_NOT_ALLOWED"
    assert outside.read_text() == "Not yours\n"


def test_a_file_is_refused_with_the_reason_in_a_container_and_where_it_cannot_be(both: Api) -> None:
    api = both
    project = Path(folder(api, "project"))
    (project / "HANDOFF.md").mkdir()
    assert "is a folder" in to_file(api, str(project)).json()["detail"]
    assert to_file(api, "/not/there").json()["code"] == "FOLDER_NOT_FOUND"
    assert to_file(api, str(project), output="paper").json()["code"] == "INVALID_REQUEST"

    api.services.settings.home_map = HomeMap(host=Path("/home/me"), container=api.home)
    refused = to_file(api, "/home/me/project")
    assert (refused.status_code, refused.json()["code"]) == (422, "UNSUPPORTED")
    assert "read-only" in refused.json()["detail"]


def test_the_plan_ends_with_the_command_that_starts_the_agent_in_the_folder(both: Api) -> None:
    api = both
    there = Path(folder(api, "dana's app"))
    quoted = f"cd {shlex.quote(str(there))} && "

    new = plan(api, CLAUDE_SESSIONS[0], folder_of(api, "claude"), cwd=str(there), text="Go on")
    key = applied(api, new)
    native = next(s["path"] for s in api.client.get(f"/api/sessions/{key}").json()["sources"]).split("/")[-1][:-6]
    assert new.json()["next_command"] == f"{quoted}claude --resume {native} 'Go on with the work in the brief above.'"

    asked = "'Read HANDOFF.md and go on with the work it describes.'"
    file = to_file(api, str(there), target=folder_of(api, "codex"))
    assert file.json()["next_command"] == f"{quoted}codex {asked}"
    assert to_file(api, str(there)).json()["next_command"] is None, "no agent was named"


def test_a_desktop_account_has_no_command_and_a_container_shows_the_hosts_paths(both: Api) -> None:
    api = both
    with api.services.index() as conn:
        account = conn.execute("SELECT id FROM profiles WHERE kind = 'desktop-account'").fetchone()[0]
    assert plan(api, CODEX_SESSION, account, text="Go on").json()["next_command"] is None

    (api.home / "project").mkdir()
    api.services.settings.home_map = HomeMap(host=Path("/home/me"), container=api.home)
    shown = plan(api, CODEX_SESSION, folder_of(api, "codex"), text="Go on", cwd="/home/me/project").json()
    assert shown["next_command"].startswith("cd /home/me/project && codex resume ")
    assert str(api.home) not in str(shown)


def test_the_brief_can_be_read_before_anything_is_planned(both: Api) -> None:
    api = both
    key = key_of(api, CLAUDE_SESSIONS[0])

    text = api.client.post(f"/api/sessions/{key}/handoff").json()["text"]

    assert text.startswith("# Handoff")
    assert words(api, applied(api, plan(api, CLAUDE_SESSIONS[0], folder_of(api, "codex")))) == [("user", text.strip())]
    api.services.settings.enable_writes = False
    assert api.client.post(f"/api/sessions/{key}/handoff").json()["text"] == text, "it writes nothing"
    assert api.client.post("/api/sessions/nope/handoff").status_code == 404
