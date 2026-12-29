"""Export several sessions as a zip (FR-SES-16, SDD 8.9)."""

import io
import zipfile
from typing import Any

import pytest

from tests.api.conftest import Api
from tests.api.test_transfer import CLAUDE_SESSIONS, CODEX_SESSION, key_of
from tests.api.test_transfer import both as both
from tests.engine.test_snapshot import tree
from tether.services import export


@pytest.fixture
def keys(both: Api) -> list[str]:
    return [key_of(both, native) for native in (*CLAUDE_SESSIONS, CODEX_SESSION)]


def ask(api: Api, keys: list[str], **more: str) -> Any:
    return api.client.post("/api/sessions/export", json={"sessions": keys, **more})


def opened(answer: Any) -> dict[str, str]:
    assert answer.status_code == 200, answer.text
    with zipfile.ZipFile(io.BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        return {name: archive.read(name).decode() for name in archive.namelist()}


@pytest.mark.parametrize("kind", ["md", "uir"])
def test_the_zip_has_the_same_file_for_each_session_as_its_own_export(both: Api, keys: list[str], kind: str) -> None:
    before = tree(both.home)

    answer = ask(both, keys, format=kind)

    alone = [both.client.get(f"/api/sessions/{key}/export", params={"format": kind}) for key in keys]
    names = [one.headers["content-disposition"].split('"')[1] for one in alone]
    assert opened(answer) == {name: one.text for name, one in zip(names, alone, strict=True)}
    assert answer.headers["content-type"] == "application/zip"
    assert answer.headers["content-disposition"].startswith('attachment; filename="tether-sessions-20')
    assert tree(both.home) == before


def test_names_that_clash_stay_apart(both: Api, keys: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(export, "file_name", lambda _session, _key, extension: f"same.{extension}")
    assert sorted(opened(ask(both, keys))) == sorted(["same.md", *(f"{key}-same.md" for key in keys[1:])])


def test_a_session_that_cannot_be_read_is_named_and_the_others_are_there(both: Api, keys: list[str]) -> None:
    next(both.home.rglob(f"{CLAUDE_SESSIONS[0]}.jsonl")).unlink()
    files = opened(ask(both, keys))
    assert len(files) == len(keys)
    assert keys[0] in files["not-exported.txt"]
    assert not any(key in files["not-exported.txt"] for key in keys[1:])


def test_a_key_twice_is_one_file_and_one_nobody_has_is_not_found(both: Api, keys: list[str]) -> None:
    assert len(opened(ask(both, [keys[0], keys[0]]))) == 1
    assert ask(both, [keys[0], "0123456789abcdef"]).json()["code"] == "NOT_FOUND"
    assert ask(both, []).status_code == 422
    assert ask(both, ["k"] * 101).status_code == 422


def test_read_only_mode_does_not_stop_it(both: Api, keys: list[str]) -> None:
    both.services.settings.read_only = True
    assert ask(both, keys[:1]).status_code == 200
