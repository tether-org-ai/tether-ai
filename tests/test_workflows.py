"""Structural contract tests for the GitHub workflows and actions (Tier 8). actionlint checks the syntax; these check
the rules the release depends on."""

import re
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = ROOT / ".github" / "workflows"
ACTIONS = ROOT / ".github" / "actions"
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


def load(name: str) -> dict[str, Any]:
    """A workflow by file name (`docs.yml`) or a repository path, with `on` as a key (YAML 1.1 reads it as True)."""
    path = WORKFLOWS / name if "/" not in name else ROOT / name
    data: dict[Any, Any] = yaml.safe_load(path.read_text())
    if True in data:
        data["on"] = data.pop(True)
    return data


def workflow_and_action_files() -> list[Path]:
    return sorted([*WORKFLOWS.glob("*.yml"), *ACTIONS.glob("*/action.yml")])


def test_every_action_is_pinned_to_a_full_sha() -> None:
    files = workflow_and_action_files()
    assert files
    for path in files:
        for number, line in enumerate(path.read_text().splitlines(), 1):
            found = re.match(r"^\s*(?:-\s*)?uses:\s*(\S+)(.*)$", line)
            if not found or found.group(1).startswith("./"):
                continue
            where = f"{path.relative_to(ROOT)}:{number}"
            assert PINNED.match(found.group(1)), f"{where}: {found.group(1)} is not pinned to a full commit SHA"
            assert re.search(r"#\s*v\d", found.group(2)), f"{where}: the pinned SHA needs its version in a comment"


def steps_of(job: dict[str, Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = job.get("steps", [])
    return steps


def test_docs_workflow_deploys_only_from_a_manual_run() -> None:
    docs = load("docs.yml")
    assert set(docs["on"]) == {"pull_request", "workflow_dispatch"}
    assert docs.get("permissions") in ({}, {"contents": "read"})
    jobs = docs["jobs"]
    deploying = [name for name, job in jobs.items() if any("deploy-pages" in s.get("uses", "") for s in steps_of(job))]
    assert len(deploying) == 1, deploying
    deploy = jobs[deploying[0]]
    assert "workflow_dispatch" in deploy["if"]
    assert deploy["permissions"] == {"pages": "write", "id-token": "write"}
    assert deploy["environment"]["name"] == "github-pages"
    for name, job in jobs.items():
        if name != deploying[0]:
            assert "pages" not in job.get("permissions", {}), f"{name} must not be able to publish"


def test_the_site_is_built_by_the_shared_action() -> None:
    action = load(".github/actions/build-site/action.yml")
    assert action["runs"]["using"] == "composite"
    commands = " ".join(s.get("run", "") for s in action["runs"]["steps"])
    assert "pnpm --dir site install --frozen-lockfile" in commands
    assert "pnpm --dir site test" in commands
    assert "pnpm --dir site build" in commands
    uploads = [s for s in action["runs"]["steps"] if "upload-pages-artifact" in s.get("uses", "")]
    assert len(uploads) == 1
    assert uploads[0]["with"]["path"] == "site/dist"
    docs = load("docs.yml")
    assert any(s.get("uses") == "./.github/actions/build-site" for job in docs["jobs"].values() for s in steps_of(job))
