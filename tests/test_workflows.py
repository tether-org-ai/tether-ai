"""Structural contract tests for the GitHub workflows and actions (Tier 8). actionlint checks the syntax; these check
the rules the release depends on."""

import json
import os
import re
import shutil
import subprocess
import tomllib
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
    (node,) = [s for s in action["runs"]["steps"] if "actions/setup-node" in s.get("uses", "")]
    assert node["with"]["package-manager-cache"] is False, "a release builds the site from scratch: no cache"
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


# publish.yml (Task 8.3.2): build -> PyPI (approved by the maintainer) -> image and site, dispatched by release.yml.


def publish_jobs() -> dict[str, Any]:
    jobs: dict[str, Any] = load("publish.yml")["jobs"]
    return jobs


def jobs_using(action: str) -> list[str]:
    return [name for name, job in publish_jobs().items() if any(action in s.get("uses", "") for s in steps_of(job))]


def test_publish_runs_only_when_dispatched() -> None:
    publish = load("publish.yml")
    assert set(publish["on"]) == {"workflow_dispatch"}
    inputs = publish["on"]["workflow_dispatch"]["inputs"]
    assert inputs["tag"]["required"] is True
    assert inputs["dry_run"] == {**inputs["dry_run"], "type": "boolean", "default": False}
    assert publish["permissions"] == {}
    assert publish["concurrency"]["group"] == "publish"
    assert publish["concurrency"]["cancel-in-progress"] is False


def test_publish_checks_the_tag_before_building() -> None:
    jobs = publish_jobs()
    guard = " ".join(s.get("run", "") for s in steps_of(jobs["guard"]))
    assert "scripts/check_release_tag.py" in guard
    assert jobs["build"]["needs"] in ("guard", ["guard"])


def test_only_the_pypi_job_uses_the_pypi_action_and_it_has_two_steps_and_the_pypi_environment() -> None:
    assert jobs_using("pypa/gh-action-pypi-publish") == ["pypi"]
    pypi = publish_jobs()["pypi"]
    assert len(steps_of(pypi)) == 2
    assert "actions/download-artifact" in steps_of(pypi)[0]["uses"]
    assert pypi["environment"]["name"] == "pypi"
    assert "password" not in steps_of(pypi)[1].get("with", {})


def test_the_pypi_job_is_the_only_one_holding_nothing_but_id_token_write() -> None:
    holders = [name for name, job in publish_jobs().items() if job.get("permissions") == {"id-token": "write"}]
    assert holders == ["pypi"]


def test_pypi_uploads_skip_files_that_already_exist() -> None:
    (step,) = [s for s in steps_of(publish_jobs()["pypi"]) if "pypi-publish" in s.get("uses", "")]
    assert step["with"]["skip-existing"] is True


def test_no_workflow_mentions_a_pypi_token_or_a_secret_other_than_github_token() -> None:
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text()
        assert not re.search(r"pypi[_-]?(api[_-]?)?token", text, re.IGNORECASE), path.name
        assert set(re.findall(r"secrets\.(\w+)", text)) <= {"GITHUB_TOKEN"}, path.name


def test_image_and_site_wait_for_pypi() -> None:
    jobs = publish_jobs()
    for name in ("image", "site"):
        assert "pypi" in jobs[name]["needs"], name
        assert "needs.pypi.result == 'success'" in jobs[name]["if"], name


def test_a_dry_run_never_pushes_or_deploys() -> None:
    risky = ("pypi-publish", "deploy-pages", "attest-build-provenance", "docker/login-action")
    for name, job in publish_jobs().items():
        for step in steps_of(job):
            uses = step.get("uses", "")
            pushes = "build-push-action" in uses and step.get("with", {}).get("push") not in (None, False)
            if not pushes and not any(action in uses for action in risky):
                continue
            conditions = (job.get("if", ""), step.get("if", ""), step.get("with", {}).get("push"))
            guarded = " ".join(str(x) for x in conditions)
            assert "inputs.dry_run" in guarded, f"{name}: {uses} must not run on a dry run"


def git(repo: Path, *args: str) -> str:
    exe = shutil.which("git")
    if exe is None:
        pytest.skip("git is not installed")
    done = subprocess.run([exe, "-C", str(repo), *args], check=True, capture_output=True, text=True)  # noqa: S603
    return done.stdout.strip()


@pytest.fixture
def released_repo(tmp_path: Path) -> Path:
    """A clone-like repository: main at 0.1.0 tagged v0.1.0, origin/main pointing at it, and v0.0.9 tagged on a commit
    main never had."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "scripts" / "check_release_tag.py").write_text((ROOT / "scripts" / "check_release_tag.py").read_text())
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "start")
    for version, branch in (("0.0.9", "side"), ("0.1.0", "main")):
        if branch == "side":
            git(repo, "checkout", "-q", "-b", "side")
        else:
            git(repo, "checkout", "-q", "main")
        (repo / "pyproject.toml").write_text(f'[project]\nname = "tether-hub"\nversion = "{version}"\n')
        (repo / "uv.lock").write_text(f'version = 1\n\n[[package]]\nname = "tether-hub"\nversion = "{version}"\n')
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", version)
        git(repo, "tag", f"v{version}")
    git(repo, "update-ref", "refs/remotes/origin/main", "main")
    return repo


def run_guard(repo: Path, tag: str, *, dry_run: bool = False) -> tuple[int, dict[str, str]]:
    (step,) = [s for s in steps_of(publish_jobs()["guard"]) if s.get("id") == "check"]
    output = repo.parent / "output"
    output.write_text("")
    runner_temp = repo.parent / "runner-temp"
    runner_temp.mkdir(exist_ok=True)
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(repo.parent),
        "GITHUB_OUTPUT": str(output),
        "RUNNER_TEMP": str(runner_temp),
        "TAG": tag,
        "DRY_RUN": "true" if dry_run else "false",
    }
    bash = shutil.which("bash")
    assert bash
    done = subprocess.run(  # noqa: S603 - the workflow's own step, the thing under test
        [bash, "-e", "-c", step["run"]], cwd=repo, env=env, capture_output=True, text=True, check=False
    )
    return done.returncode, dict(line.split("=", 1) for line in output.read_text().splitlines() if "=" in line)


def test_the_publish_guard_accepts_a_release_tag_on_main(released_repo: Path) -> None:
    status, out = run_guard(released_repo, "v0.1.0")
    assert status == 0
    assert out == {"version": "0.1.0", "minor": "0.1", "sha": git(released_repo, "rev-parse", "v0.1.0^{commit}")}


@pytest.mark.parametrize("tag", ["v0.0.9", "v0.2.0", "main", "side", "--help"])
def test_the_publish_guard_refuses_anything_else(released_repo: Path, tag: str) -> None:
    status, out = run_guard(released_repo, tag)
    assert status != 0
    assert out == {}


def test_a_dry_run_publishes_main_at_its_version(released_repo: Path) -> None:
    status, out = run_guard(released_repo, "anything", dry_run=True)
    assert status == 0
    assert out == {"version": "0.1.0", "minor": "0.1", "sha": git(released_repo, "rev-parse", "main")}


# release.yml and the release-please config (Task 8.3.3).

LOCK_VERSION = "$.package[?(@.name.value=='tether-hub')].version"


def test_release_dispatches_publish_from_main_with_the_tag() -> None:
    jobs = load("release.yml")["jobs"]
    publish = jobs["publish"]
    assert publish["needs"] in ("release-please", ["release-please"])
    assert publish["if"].replace(" ", "") == "needs.release-please.outputs.created=='true'"
    assert publish["permissions"] == {"actions": "write"}
    (step,) = steps_of(publish)
    assert step["env"]["GH_TOKEN"] == "${{ github.token }}"
    assert step["env"]["TAG"] == "${{ needs.release-please.outputs.tag }}"
    # No checkout in this job, so gh is told the repository.
    expected = 'gh workflow run publish.yml --repo "$GITHUB_REPOSITORY" --ref main -f tag="$TAG"'
    assert step["run"].split() == expected.split()
    for name, job in jobs.items():
        if name != "publish":
            assert "actions" not in job.get("permissions", {}), f"{name} must not be able to start workflows"


def release_package() -> dict[str, Any]:
    config = json.loads((ROOT / ".github" / "release-please-config.json").read_text())
    package: dict[str, Any] = config["packages"]["."]
    return package


def test_the_release_config_updates_the_lock_file_entry() -> None:
    assert {"type": "toml", "path": "uv.lock", "jsonpath": LOCK_VERSION} in release_package()["extra-files"]


def as_release_please_reads_toml(node: Any) -> Any:
    """release-please's TOML updater wraps every value that is not a table or an array in an object, to know where it
    sits in the file (src/util/toml-edit.ts), so a JSONPath filter has to compare `@.name.value`, not `@.name`."""
    if isinstance(node, dict):
        return {key: as_release_please_reads_toml(value) for key, value in node.items()}
    if isinstance(node, list):
        return [as_release_please_reads_toml(value) for value in node]
    return {"value": node}


def test_the_release_config_points_at_the_one_tether_hub_entry_in_uv_lock() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    jsonpath = release_package()["extra-files"][0]["jsonpath"]
    match = re.fullmatch(r"\$\.package\[\?\(@\.([\w.]+)=='([^']+)'\)\]\.version", jsonpath)
    assert match, jsonpath
    keys, wanted = match[1].split("."), match[2]
    assert wanted == release_package()["package-name"]

    def read(entry: Any) -> Any:
        for key in keys:
            entry = entry.get(key) if isinstance(entry, dict) else None
        return entry

    wrapped = as_release_please_reads_toml(lock)["package"]
    entries = [p for p, seen in zip(lock["package"], wrapped, strict=True) if read(seen) == wanted]
    assert len(entries) == 1, f"release-please would find {len(entries)} entries with {jsonpath}"
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    assert entries[0]["version"] == version


# ci.yml (Task 8.4.5): the acceptance suite against the built wheel and image, and a macOS wheel smoke test.


def ci_jobs() -> dict[str, Any]:
    jobs: dict[str, Any] = load("ci.yml")["jobs"]
    return jobs


def commands_of(job: dict[str, Any]) -> str:
    return "\n".join(s.get("run", "") for s in steps_of(job))


def test_ci_acceptance_and_image_jobs_wait_for_the_package_job() -> None:
    jobs = ci_jobs()
    accept, image = jobs["accept"], jobs["image"]
    assert accept["name"] == "Acceptance"
    assert image["name"] == "Image"
    for job in (accept, image):
        assert job["needs"] in ("package", ["package"])
        downloads = [s for s in steps_of(job) if "actions/download-artifact" in s.get("uses", "")]
        assert [s["with"]["name"] for s in downloads] == ["dist"]
    assert "scripts/accept.sh wheel" in commands_of(accept)
    assert "scripts/smoke_test_image.sh" in commands_of(image)
    assert "scripts/accept.sh compose" in commands_of(image)


def test_the_macos_smoke_job_is_informational() -> None:
    jobs = ci_jobs()
    smoke = jobs["smoke-macos"]
    assert smoke["name"] == "Wheel smoke on macOS"
    assert smoke["runs-on"] == "macos-latest"
    assert "scripts/smoke_test_wheel.sh" in commands_of(smoke)
    for name, job in jobs.items():
        needs = job.get("needs", [])
        assert "smoke-macos" not in ([needs] if isinstance(needs, str) else needs), f"{name} must not wait for macOS"


def test_pnpm_has_one_version_wherever_it_runs_from() -> None:
    """`pnpm --dir web` runs from the repository root, where corepack takes pnpm's version from the root package.json.

    Without that pin corepack fetches the newest pnpm, which refuses to run in a project that pins an older one.
    """
    root = Path(__file__).resolve().parents[1]
    pins = {
        folder: json.loads((root / folder / "package.json").read_text())["packageManager"]
        for folder in (".", "web", "site")
    }
    assert len(set(pins.values())) == 1, pins
