"""`tether history`, `tether undo` and the plan prompt every writing command shares (SDD 12.2, FR-SAFE-07)."""

import json
import sys
from pathlib import Path
from typing import Annotated, Any

import pytest
import typer
from typer.testing import CliRunner

from tests.api.test_plans import fake_registry, touch
from tether.cli import app as cli
from tether.cli import changes
from tether.cli.output import JsonOption
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.container import Services, build_services

runner = CliRunner()


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Services, Path]:
    agent = tmp_path / "agent"
    agent.mkdir()
    registry, _ = fake_registry(agent)
    services = build_services(Settings(home=tmp_path / "home", enable_writes=True), registry)
    services.writes.builders["touch"] = touch
    monkeypatch.setattr(changes, "open_services", lambda: services)
    history_db.migrate(services.data.history_db, "0.0.0")

    probe = typer.Typer()

    @probe.command("write")
    def write_command(
        text: str = "hello",
        yes: Annotated[bool, typer.Option("--yes")] = False,
        dry_run: Annotated[bool, typer.Option("--dry-run")] = False,
        as_json: JsonOption = False,
    ) -> None:
        plan = services.writes.build("touch", {"name": "a.txt", "text": text})
        changes.run_plan(services, plan, yes=yes, dry_run=dry_run, as_json=as_json)

    @probe.command("unused")
    def unused() -> None:  # a second command keeps `write` a sub-command
        """Unused."""

    monkeypatch.setattr(sys.modules[__name__], "PROBE", probe, raising=False)
    return services, agent


PROBE = typer.Typer()  # replaced by the `world` fixture


def write(*args: str, input_text: str | None = None) -> Any:
    return runner.invoke(PROBE, ["write", *args], input=input_text)


def test_a_dry_run_shows_the_plan_and_changes_nothing(world: tuple[Services, Path]) -> None:
    _, agent = world

    result = write("--dry-run")

    assert result.exit_code == 0
    assert "Write a.txt" in result.output
    assert "Dry run: nothing was changed." in result.output
    assert not (agent / "a.txt").exists()


def test_answering_no_applies_nothing(world: tuple[Services, Path]) -> None:
    _, agent = world

    result = write(input_text="n\n")

    assert result.exit_code == 1
    assert "Apply this change?" in result.output
    assert "Cancelled" in result.output
    assert not (agent / "a.txt").exists()


def test_answering_yes_applies_and_says_how_to_undo(world: tuple[Services, Path]) -> None:
    _, agent = world

    result = write(input_text="y\n")

    assert result.exit_code == 0
    assert (agent / "a.txt").read_text() == "hello"
    assert "To undo it: tether undo " in result.output


def test_yes_skips_the_question(world: tuple[Services, Path]) -> None:
    _, agent = world

    result = write("--yes")

    assert result.exit_code == 0
    assert "Apply this change?" not in result.output
    assert (agent / "a.txt").exists()


def test_json_needs_yes_or_dry_run(world: tuple[Services, Path]) -> None:
    assert write("--json").exit_code == 2


def test_json_prints_the_operation_and_nothing_else(world: tuple[Services, Path]) -> None:
    result = write("--yes", "--json")

    body = json.loads(result.output)
    assert body["applied"] is True
    assert body["operation"]["title"] == "Write a.txt"


def test_a_running_agent_exits_3_and_writes_nothing(
    world: tuple[Services, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    services, agent = world
    monkeypatch.setattr(services.registry.adapters["fake"].adapter, "is_live", lambda _p: True)
    plan_only = services.writes.build("touch", {"name": "a.txt", "text": "x"})

    result = write("--yes")

    assert result.exit_code == 3
    assert "in use" in result.output.lower() or "running" in result.output.lower()
    assert not (agent / "a.txt").exists()
    assert plan_only.cautions  # the preview already said so


def test_a_file_changed_since_the_plan_exits_4(world: tuple[Services, Path]) -> None:
    services, agent = world
    (agent / "a.txt").write_text("old")
    plan = services.writes.build("touch", {"name": "a.txt", "text": "new"})
    (agent / "a.txt").write_text("someone else")

    with pytest.raises(typer.Exit) as stopped:
        changes.run_plan(services, plan, yes=True, dry_run=False, as_json=False)

    assert stopped.value.exit_code == 4
    assert (agent / "a.txt").read_text() == "someone else"


def test_writes_that_are_switched_off_exit_3(world: tuple[Services, Path]) -> None:
    services, _ = world
    services.settings.enable_writes = False

    assert write("--yes").exit_code == 3
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 3


def test_history_is_empty_at_first_and_lists_changes_after(world: tuple[Services, Path]) -> None:
    assert "No changes yet." in runner.invoke(cli, ["history"]).output

    write("--yes")
    shown = runner.invoke(cli, ["history"]).output
    as_json = json.loads(runner.invoke(cli, ["history", "--json"]).output)

    assert "Write a.txt" in shown
    assert "applied" in shown
    assert [o["title"] for o in as_json["operations"]] == ["Write a.txt"]


def test_undo_last_puts_the_file_back_after_a_question(world: tuple[Services, Path]) -> None:
    _, agent = world
    write("--yes")

    result = runner.invoke(cli, ["undo", "last"], input="y\n")

    assert result.exit_code == 0
    assert "Undo: Write a.txt" in result.output
    assert not (agent / "a.txt").exists()


def test_undo_takes_the_start_of_an_id(world: tuple[Services, Path]) -> None:
    services, agent = world
    write("--yes")
    (op, _) = services.writes.history(1, 0)[0]

    result = runner.invoke(cli, ["undo", op.id[:12], "--yes"])

    assert result.exit_code == 0
    assert not (agent / "a.txt").exists()


def test_undo_dry_run_changes_nothing(world: tuple[Services, Path]) -> None:
    _, agent = world
    write("--yes")

    result = runner.invoke(cli, ["undo", "last", "--dry-run"])

    assert result.exit_code == 0
    assert "Dry run" in result.output
    assert (agent / "a.txt").exists()


def test_undo_with_a_file_changed_since_exits_4_and_names_it_until_forced(world: tuple[Services, Path]) -> None:
    _, agent = world
    write("--yes")
    (agent / "a.txt").write_text("edited after")

    refused = runner.invoke(cli, ["undo", "last", "--yes"])
    forced = runner.invoke(cli, ["undo", "last", "--yes", "--force"])

    assert refused.exit_code == 4
    assert str(agent / "a.txt") in refused.output
    assert forced.exit_code == 0
    assert not (agent / "a.txt").exists()


def test_undo_of_something_unknown_exits_1(world: tuple[Services, Path]) -> None:
    assert runner.invoke(cli, ["undo", "last", "--yes"]).exit_code == 1
    assert runner.invoke(cli, ["undo", "ABCDEFGH", "--yes"]).exit_code == 1
    assert runner.invoke(cli, ["undo", "!!", "--yes"]).exit_code == 1
