"""Write plans and operations (SDD 4.3): what an adapter hands to the safe-write engine."""

import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from tether.domain.identity import SessionRef
from tether.domain.operations import (
    PLAN_LIFETIME,
    ActionKind,
    FileAction,
    GuardSpec,
    Operation,
    PreviewItem,
    SessionCheck,
    VerifySpec,
    WritePlan,
)

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
ROOT = Path("/home/me/.codex")
HASH = hashlib.sha256(b"before").hexdigest()


def plan(*actions: FileAction) -> WritePlan:
    return WritePlan(
        id="plan-1",
        kind="delete",
        title="Delete a session",
        actions=list(actions),
        guards=[GuardSpec(agent="codex", profile_id="p1")],
        verify=VerifySpec(
            sessions=[SessionCheck(ref=SessionRef(agent="codex", profile_id="p1", native_id="s1"), exists=False)]
        ),
        preview=[PreviewItem(path=ROOT / "a.jsonl", change="delete", summary="The transcript")],
        warnings=["Codex could not say its version"],
        projects=[Path("/home/me/work")],
        created_at=NOW,
    )


def test_a_plan_round_trips_through_json_with_binary_content_and_sql() -> None:
    built = plan(
        FileAction(kind="create", path=ROOT / "a.bin", content=b"\x00\xff\n"),
        FileAction(kind="sqlite", path=ROOT / "s.sqlite", sql=[("DELETE FROM t WHERE id = ?", ("s1",))]),
    )

    again = WritePlan.model_validate_json(built.model_dump_json())

    assert again == built
    assert again.actions[0].content == b"\x00\xff\n"
    assert again.actions[1].sql == [("DELETE FROM t WHERE id = ?", ("s1",))]


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "create"},
        {"kind": "replace", "content": b"x"},
        {"kind": "replace", "expected_hash": HASH},
        {"kind": "delete"},
        {"kind": "symlink"},
        {"kind": "copytree"},
        {"kind": "sqlite"},
    ],
)
def test_an_action_without_what_its_kind_needs_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        FileAction(path=ROOT / "a", **fields)


@pytest.mark.parametrize(("kind", "field"), [("symlink", "path"), ("move", "path"), ("move", "target")])
def test_a_relative_path_is_refused(kind: ActionKind, field: str) -> None:
    fields: dict[str, Any] = {"path": ROOT / "a", "target": ROOT / "b", field: Path("relative/file")}

    with pytest.raises(ValidationError):
        FileAction(kind=kind, expected_hash="0" * 64, **fields)


def test_a_link_may_point_at_a_relative_place() -> None:
    link = FileAction(kind="symlink", path=ROOT / "a", target=Path("../b"))

    assert link.target == Path("../b")


def test_a_plan_expires_ten_minutes_after_it_was_built() -> None:
    built = plan()

    assert timedelta(minutes=10) == PLAN_LIFETIME
    assert built.expires_at == NOW + PLAN_LIFETIME
    assert not built.expired(NOW + timedelta(minutes=9, seconds=59))
    assert built.expired(NOW + PLAN_LIFETIME)


def test_the_form_kept_in_the_journal_holds_nothing_that_could_be_a_secret() -> None:
    secret = b"API_KEY=sk-not-a-real-key"
    built = plan(
        FileAction(kind="replace", path=ROOT / "config.toml", content=secret, expected_hash=HASH),
        FileAction(kind="sqlite", path=ROOT / "s.sqlite", sql=[("UPDATE t SET token = ?", ("sk-not-a-real-row",))]),
    ).model_copy(
        update={
            "preview": [
                PreviewItem(path=ROOT / "config.toml", change="change", summary="Add a server", diff="+sk-in-a-diff")
            ]
        }
    )

    kept = built.without_content()
    text = kept.model_dump_json()

    assert kept.actions[0].content is None
    assert kept.actions[0].content_hash == hashlib.sha256(secret).hexdigest()
    assert kept.actions[1].sql == [("UPDATE t SET token = ?", ())]
    assert [(item.path, item.summary, item.diff) for item in kept.preview] == [
        (ROOT / "config.toml", "Add a server", None)
    ]
    assert "sk-" not in text
    assert WritePlan.model_validate_json(text) == kept


def test_an_operation_keeps_its_plan_and_outcome() -> None:
    done = Operation(id="01J0", plan=plan(), status="applied", snapshot_id="01J0", started_at=NOW, finished_at=NOW)

    assert Operation.model_validate_json(done.model_dump_json()) == done
    assert done.result == {}
    assert done.undo_of is None
    with pytest.raises(ValidationError):
        Operation.model_validate({**done.model_dump(), "status": "half-done"})


def test_warnings_are_added_once_and_the_plan_stays_applicable() -> None:
    built = plan()

    warned = built.with_warnings("Codex 0.200 is newer than tested", "Codex could not say its version")
    again = warned.with_warnings("Codex 0.200 is newer than tested")

    assert warned.warnings == ["Codex could not say its version", "Codex 0.200 is newer than tested"]
    assert again == warned
    assert built.warnings == ["Codex could not say its version"]


def test_cautions_are_added_once_and_apart_from_the_warnings() -> None:
    cautioned = plan().with_cautions("Codex is running", "Codex is running").with_cautions("Codex is running")

    assert cautioned.cautions == ["Codex is running"]
    assert cautioned.warnings == ["Codex could not say its version"]
