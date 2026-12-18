"""What deleting a Claude session takes away: its transcript, its sub-agent folder, and the Desktop pointers."""

from collections.abc import Callable
from pathlib import Path

from tether.adapters.claude.adapter import Adapter
from tether.domain.session import SessionMeta, SessionSource


def first_session(home: Path) -> tuple[Adapter, SessionMeta]:
    adapter = Adapter(home=home, env={}, platform="linux")
    (profile,) = [p for p in adapter.detect() if p.kind == "config-dir"]
    plain = (m for m in adapter.list_sessions(profile) if [src.role for src in m.sources] == ["transcript"])
    return adapter, next(plain)


def test_the_transcript_is_deleted(fixture_home: Callable[..., Path]) -> None:
    adapter, meta = first_session(fixture_home("claude/2.1.339"))

    actions = adapter.plan_delete(meta)

    (transcript,) = [s.path for s in meta.sources if s.role == "transcript"]
    assert [(a.kind, a.path) for a in actions] == [("delete", transcript)]
    assert actions[0].expected_hash is not None


def test_the_sub_agent_folder_beside_the_transcript_goes_with_it(fixture_home: Callable[..., Path]) -> None:
    adapter, meta = first_session(fixture_home("claude/2.1.339"))
    transcript = meta.sources[0].path
    sidecar = transcript.with_suffix("")
    (sidecar / "subagents").mkdir(parents=True)
    (sidecar / "subagents" / "agent-1.jsonl").write_text("{}\n")

    actions = adapter.plan_delete(meta)

    assert sorted(a.path for a in actions) == sorted([transcript, sidecar])


def test_desktop_pointers_are_deleted_too(fixture_home: Callable[..., Path], tmp_path: Path) -> None:
    adapter, meta = first_session(fixture_home("claude/2.1.339"))
    pointer = tmp_path / "pointer.json"
    pointer.write_text("{}")
    with_pointer = meta.model_copy(update={"sources": [*meta.sources, SessionSource(role="pointer", path=pointer)]})

    assert pointer in [a.path for a in adapter.plan_delete(with_pointer)]
