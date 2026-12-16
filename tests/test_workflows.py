"""Structural contract tests for the GitHub workflows and actions (Tier 8). actionlint checks the syntax; these check
the rules the release depends on."""

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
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


FAKE_GH = """#!/bin/sh
# Releases: v0.1.0 (cut from main) and v0.0.9 (made on a commit main never had). $LATEST is the latest release.
case "$1 $2" in
  "release view")
    case "$3" in
      --repo) echo "$LATEST" ;;
      v0.1.0|v0.0.9) echo "$3" ;;
      *) echo "release not found" >&2; exit 1 ;;
    esac ;;
  "api repos/tether-org-ai/tether-ai/compare/main...v0.1.0") echo behind ;;
  "api repos/tether-org-ai/tether-ai/compare/main...v0.0.9") echo diverged ;;
  *) echo "unexpected: gh $*" >&2; exit 2 ;;
esac
"""


def run_ref_step(tmp_path: Path, event: str, ref: str, latest: str = "v0.1.0") -> tuple[int, str]:
    """Runs the docs workflow's "pick the ref" step with a fake gh; returns its exit status and the ref it chose."""
    step = next(s for s in steps_of(load("docs.yml")["jobs"]["build"]) if s.get("id") == "ref")
    gh = tmp_path / "bin" / "gh"
    gh.parent.mkdir(exist_ok=True)
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    output = tmp_path / "output"
    output.write_text("")
    env = {
        "PATH": f"{gh.parent}:{os.environ['PATH']}",
        "GITHUB_OUTPUT": str(output),
        "GITHUB_SHA": "abc123",
        "GITHUB_REPOSITORY": "tether-org-ai/tether-ai",
        "EVENT": event,
        "INPUT_REF": ref,
        "LATEST": latest,
    }
    bash = shutil.which("bash")
    assert bash
    # The script is the workflow's own step from this repository, the thing under test.
    done = subprocess.run([bash, "-e", "-c", step["run"]], env=env, capture_output=True, text=True, check=False)  # noqa: S603
    chosen = dict(line.split("=", 1) for line in output.read_text().splitlines() if "=" in line)
    return done.returncode, chosen.get("ref", "")


@pytest.mark.parametrize(
    ("event", "ref", "expected"),
    [("pull_request", "", "abc123"), ("workflow_dispatch", "", "v0.1.0"), ("workflow_dispatch", "v0.1.0", "v0.1.0")],
)
def test_the_docs_workflow_builds_the_commit_or_a_release(tmp_path: Path, event: str, ref: str, expected: str) -> None:
    assert run_ref_step(tmp_path, event, ref) == (0, expected)


@pytest.mark.parametrize("ref", ["main", "dev", "v9.9.9", "v0.0.9", "v0.1.0-rc1", "refs/heads/v0.1.0", "v0.1.0 --x"])
def test_a_manual_docs_run_publishes_only_a_release_tag(tmp_path: Path, ref: str) -> None:
    status, chosen = run_ref_step(tmp_path, "workflow_dispatch", ref)
    assert status != 0
    assert chosen == ""


def test_the_latest_release_is_not_published_unless_main_has_its_commit(tmp_path: Path) -> None:
    status, chosen = run_ref_step(tmp_path, "workflow_dispatch", "", latest="v0.0.9")
    assert status != 0
    assert chosen == ""
