"""A path written into an agent's own file is the host's, not the container's."""

from pathlib import Path

from tether.domain.operations import FileAction
from tether.infra.settings import HomeMap, Settings
from tether.services.host_paths import on_host

ROLLOUT = Path("/host-home/.codex/sessions/2026/12/20/rollout-x.jsonl")
DB = Path("/host-home/.codex/state_5.sqlite")


def plan() -> list[FileAction]:
    return [
        FileAction(kind="create", path=ROLLOUT, content=b"{}\n"),
        FileAction(
            kind="sqlite",
            path=DB,
            sql=[
                (
                    "INSERT INTO threads (rollout_path, title) VALUES (?, ?)",
                    (str(ROLLOUT), str(ROLLOUT) + " is a title"),
                )
            ],
        ),
    ]


def test_in_a_container_the_database_names_the_rollout_by_its_host_path(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, home_map=HomeMap(Path("/home/me"), Path("/host-home")))
    actions = on_host(settings, plan())
    assert actions[0].path == ROLLOUT, "the file is still written where the container sees it"
    assert actions[1].sql == [
        (
            "INSERT INTO threads (rollout_path, title) VALUES (?, ?)",
            ("/home/me/.codex/sessions/2026/12/20/rollout-x.jsonl", str(ROLLOUT) + " is a title"),
        )
    ], "only a value that is the file's path is translated, never text that merely starts with it"


def test_outside_a_container_nothing_changes(tmp_path: Path) -> None:
    assert on_host(Settings(home=tmp_path), plan()) == plan()
