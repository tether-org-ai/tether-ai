"""Send several sessions at once (FR-SES-16, SDD 8.9): one plan each, one job, and one undo for all."""

import os
from pathlib import Path
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.test_transfer import CLAUDE_SESSIONS, CODEX_SESSION, all_keys, key_of, new_sessions, profile_of, wait
from tests.api.test_transfer import both as both
from tests.engine.test_snapshot import tree

pytestmark = pytest.mark.usefixtures("gate_open")


@pytest.fixture
def three(both: Api) -> list[str]:
    return [key_of(both, native) for native in CLAUDE_SESSIONS]


def prepare(api: Api, keys: list[str], kind: str = "transfer", **params: Any) -> dict[str, Any]:
    body = {"sessions": keys, "target": profile_of(api, "codex"), **params}
    done = wait(api, api.client.post(f"/api/batches/{kind}", json=body))
    assert done["status"] == "done", done
    return look(api, done["result"]["batch_id"])


def look(api: Api, batch: str) -> dict[str, Any]:
    return api.client.get(f"/api/batches/{batch}").json()  # type: ignore[no-any-return]


def run(api: Api, batch: str) -> list[dict[str, Any]]:
    assert wait(api, api.client.post(f"/api/batches/{batch}/apply"))["status"] == "done"
    return look(api, batch)["items"]  # type: ignore[no-any-return]


@pytest.mark.parametrize("kind", ["transfer", "handoff"])
def test_each_session_is_a_change_of_its_own_and_one_undo_takes_all_back(
    both: Api, three: list[str], kind: str
) -> None:
    before, known = tree(both.home), all_keys(both)

    batch = prepare(both, three, kind)
    assert [item["session"] for item in batch["items"]] == three
    assert all(item["problem"] is None and item["warnings"] for item in batch["items"])
    assert tree(both.home) == before, "a preview writes nothing"

    items = run(both, batch["id"])
    assert len({item["operation_id"] for item in items}) == 3
    assert all(item["problem"] is None for item in items)
    assert (items[0]["next_command"] is None) == (kind == "transfer")
    assert len(new_sessions(both, known)) == 3
    operations = both.client.get("/api/operations").json()["operations"]
    assert {(o["kind"], o["batch"]) for o in operations} == {(kind, batch["id"])}

    undone = wait(both, both.client.post(f"/api/batches/{batch['id']}/undo"))
    assert undone["result"] == {"undone": 3, "failed": []}
    assert tree(both.home) == before
    assert all_keys(both) == known
    assert both.client.post(f"/api/batches/{batch['id']}/undo").status_code == 404


def test_one_that_cannot_be_sent_does_not_stop_the_others(both: Api, three: list[str]) -> None:
    codex, gone = key_of(both, CODEX_SESSION), "0123456789abcdef"

    batch = prepare(both, [three[0], codex, gone, three[1]])
    assert [item["code"] for item in batch["items"]] == [None, "UNSUPPORTED", "NOT_FOUND", None]
    assert "already a Codex session" in batch["items"][1]["problem"]

    items = run(both, batch["id"])
    assert [item["operation_id"] is not None for item in items] == [True, False, False, True]


def test_a_session_that_went_on_since_the_preview_is_not_sent(both: Api, three: list[str]) -> None:
    batch = prepare(both, three)
    transcript = next(both.home.rglob(f"{CLAUDE_SESSIONS[1]}.jsonl"))
    transcript.write_text(transcript.read_text() + transcript.read_text().splitlines()[-1] + "\n")
    scanner = both.services.new_scanner()
    scanner.scan_all()
    scanner.conn.close()

    items = run(both, batch["id"])

    assert [item["code"] for item in items] == [None, "HASH_CONFLICT", None]


def test_a_write_that_fails_is_put_back_and_the_next_one_goes_on(
    both: Api, three: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    batch = prepare(both, three)
    writes, real, calls = both.services.writes, both.services.writes._verify, []

    def verify(plan: Any) -> list[str]:
        calls.append(plan)
        return ["not as it should be"] if len(calls) == 2 else real(plan)

    monkeypatch.setattr(writes, "_verify", verify)
    items = run(both, batch["id"])

    assert [item["code"] for item in items] == [None, "VERIFY_FAILED", None]
    kinds = [o["status"] for o in both.client.get("/api/operations").json()["operations"]]
    assert kinds == ["applied", "rolled_back", "applied"]


def test_undoing_all_says_which_change_has_to_stay(both: Api, three: list[str]) -> None:
    before = set((both.home / ".codex").rglob("*.jsonl"))
    batch = prepare(both, three)
    run(both, batch["id"])
    made = sorted(set((both.home / ".codex").rglob("rollout-*.jsonl")) - before)
    text = made[0].read_text()
    made[0].write_text(text.replace("{", "{ ", 1))
    os.utime(made[0], (1, 1))

    undone = wait(both, both.client.post(f"/api/batches/{batch['id']}/undo"))["result"]

    assert undone["undone"] == 2
    assert [("changed since" in f["problem"], f["title"][:4]) for f in undone["failed"]] == [(True, "Send")]
    assert [p for p in made if p.exists()] == [made[0]]


def test_a_batch_is_applied_once_and_not_after_ten_minutes(both: Api, three: list[str]) -> None:
    batch = prepare(both, three[:1])["id"]
    run(both, batch)
    again = both.client.post(f"/api/batches/{batch}/apply")
    assert (again.status_code, again.json()["code"]) == (422, "UNSUPPORTED")

    late = prepare(both, three[:1])["id"]
    old = both.services.batches.get(late)
    old.created_at = old.created_at.replace(year=2020)
    assert both.client.post(f"/api/batches/{late}/apply").json()["code"] == "PLAN_EXPIRED"


@pytest.mark.parametrize(
    ("kind", "params", "code"),
    [
        ("delete", {}, "UNSUPPORTED"),
        ("transfer", {"sessions": []}, "INVALID_REQUEST"),
        ("transfer", {"target": None}, "INVALID_REQUEST"),
        ("transfer", {"title": "One name for all"}, "INVALID_REQUEST"),
        ("handoff", {"text": "The same words for all"}, "INVALID_REQUEST"),
    ],
)
def test_a_request_that_is_not_for_several_sessions_is_refused(
    both: Api, three: list[str], kind: str, params: dict[str, Any], code: str
) -> None:
    refused = both.client.post(f"/api/batches/{kind}", json={"sessions": three, "target": "x", **params})
    assert refused.json()["code"] == code


def test_a_preview_nobody_made_is_not_found(both: Api, tmp_path: Path) -> None:
    for call in (both.client.get("/api/batches/nope"), both.client.post("/api/batches/nope/apply")):
        assert (call.status_code, call.json()["code"]) == (404, "NOT_FOUND")


def test_sessions_sent_again_are_updated_and_undo_right_after_is_not_stopped_by_our_own_writes(
    both: Api, three: list[str]
) -> None:
    batch = prepare(both, three)
    run(both, batch["id"])
    updated = prepare(both, three)
    assert all("updated" in " ".join(item["warnings"]) for item in updated["items"])
    assert [item["code"] for item in run(both, updated["id"])] == [None] * 3
    undone = wait(both, both.client.post(f"/api/batches/{updated['id']}/undo"))["result"]
    assert undone == {"undone": 3, "failed": []}
