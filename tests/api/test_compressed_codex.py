"""Codex sessions it compressed to `.jsonl.zst`, behind the API: nothing about them differs from the others."""

from pathlib import Path
from typing import Any

import pytest

from tests.adapters.codex.rollouts import compress
from tests.adapters.codex.test_adapter import age
from tests.api.conftest import Api
from tests.api.test_delete_session import files_of
from tests.api.test_transfer import (
    CLAUDE_SESSIONS,
    CODEX_SESSION,
    _send,
    all_keys,
    both,
    folder,
    key_of,
    new_sessions,
    wait,
)

__all__ = ["both"]
pytestmark = pytest.mark.usefixtures("gate_open")


def rescan(api: Api) -> Any:
    scanner = api.services.new_scanner()
    try:
        return scanner.scan_all()
    finally:
        scanner.conn.close()


def compress_all(api: Api) -> list[Path]:
    return [compress(p) for p in sorted((api.home / ".codex" / "sessions").rglob("rollout-*.jsonl"))]


def codex_sessions(api: Api) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = api.client.get("/api/sessions", params={"agent": "codex"}).json()["items"]
    return items


def test_sessions_stay_in_the_list_the_counts_and_the_search_after_codex_compresses_them(both: Api) -> None:
    api, before = both, codex_sessions(both)
    key = key_of(api, CODEX_SESSION)
    messages = api.client.get(f"/api/sessions/{key}/messages").json()
    assert len(before) == 2

    compress_all(api)
    report = rescan(api)

    assert (report.removed, report.new, report.failures) == (0, 0, [])
    kept = ("key", "title", "preview", "message_count", "updated_at", "cwd")
    assert [{k: s[k] for k in kept} for s in codex_sessions(api)] == [{k: s[k] for k in kept} for s in before]
    agents = {f["value"]: f["count"] for f in api.client.get("/api/sessions/facets").json()["agents"]}
    assert agents["codex"] == 2, "the sidebar shows an agent only while it has sessions"
    assert api.client.get(f"/api/sessions/{key}/messages").json() == messages


def test_a_damaged_one_is_reported_and_the_others_stay(both: Api) -> None:
    api = both
    damaged = next(p for p in compress_all(api) if CODEX_SESSION in p.name)
    damaged.write_bytes(b"not zstd at all")

    report = rescan(api)

    assert [f.where for f in report.failures] == [key_of(api, CODEX_SESSION)]
    assert "damaged" in report.failures[0].error
    assert len(codex_sessions(api)) == 2


def test_an_edit_says_what_it_does_and_undo_brings_the_compressed_file_back(both: Api) -> None:
    api = both
    compress_all(api)
    rescan(api)
    key, before = key_of(api, CODEX_SESSION), files_of(api.home)
    shown = api.client.get(f"/api/sessions/{key}/messages", params={"limit": 200}).json()["items"]
    message = next(m["id"] for m in shown if m["role"] == "user" and any(b["type"] == "text" for b in m["blocks"]))

    plan = api.client.post("/api/plans/edit", json={"session": key, "message": message, "text": "New words"})
    assert plan.status_code == 200, plan.text
    assert [(p["change"], Path(p["path"]).suffix) for p in plan.json()["preview"]] == [
        ("change", ".jsonl"),
        ("delete", ".zst"),
    ]
    assert "compressed copy" in plan.json()["preview"][1]["summary"]
    assert wait(api, api.client.post(f"/api/plans/{plan.json()['id']}/apply"))["status"] == "done"
    shown = api.client.get(f"/api/sessions/{key}/messages", params={"limit": 200}).json()["items"]
    edited = next(m for m in shown if m["id"] == message)
    assert next(b["text"] for b in edited["blocks"] if b["type"] == "text") == "New words"

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert files_of(api.home) == before


def test_delete_and_undo_of_a_compressed_session(both: Api) -> None:
    api = both
    compress_all(api)
    rescan(api)
    key, before = key_of(api, CODEX_SESSION), files_of(api.home)

    plan = api.client.post("/api/plans/delete", json={"session": key}).json()
    assert wait(api, api.client.post(f"/api/plans/{plan['id']}/apply"))["status"] == "done"
    assert api.client.get(f"/api/sessions/{key}").status_code == 404
    assert not list(api.home.rglob(f"*{CODEX_SESSION}*.zst"))

    (operation,) = api.client.get("/api/operations").json()["operations"]
    assert wait(api, api.client.post(f"/api/operations/{operation['id']}/undo", json={}))["status"] == "done"
    assert files_of(api.home) == before


def test_a_sent_session_codex_compressed_is_updated_and_was_not_continued(both: Api) -> None:
    api, before = both, all_keys(both)
    first = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "first"))
    assert wait(api, api.client.post(f"/api/plans/{first.json()['id']}/apply"))["status"] == "done"
    (new,) = new_sessions(api, before)
    rollout = max((api.home / ".codex" / "sessions").rglob("rollout-*.jsonl"), key=lambda p: p.stat().st_mtime)
    age(rollout, 8 * 86_400)
    compressed = compress(rollout)
    rescan(api)

    again = _send(api, CLAUDE_SESSIONS[0], cwd=folder(api, "second"))

    assert again.json()["title"].startswith("Update the Codex session made from")
    assert not any("continued" in c for c in again.json()["cautions"]), "compressing it changed none of its words"
    assert any(p["change"] == "delete" and "compressed copy" in p["summary"] for p in again.json()["preview"])
    assert wait(api, api.client.post(f"/api/plans/{again.json()['id']}/apply"))["status"] == "done"
    assert new_sessions(api, before) == [new], "no second session was made"
    assert b"/second" in rollout.read_bytes()
    assert not compressed.exists()
