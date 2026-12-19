"""Open a package over HTTP, and read it before it is added anywhere (FR-SHR-03)."""

import io
import zipfile
from datetime import UTC, datetime

import pytest

from tests.api.conftest import Api
from tests.engine.test_snapshot import tree

pytestmark = pytest.mark.usefixtures("gate_open")


def a_package(api: Api) -> bytes:
    items = api.client.get("/api/sessions").json()["items"]
    key = next(i for i in items if i["title"])["key"]
    response = api.client.post(f"/api/sessions/{key}/share", json={"shared_by": "Dana", "note": "see this"})
    assert response.status_code == 200
    return bytes(response.content)


def test_a_package_opens_and_its_session_reads_without_touching_an_agent_folder(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    package = a_package(api)
    before = tree(api.home / ".claude")

    opened = api.client.post("/api/packages", content=package, headers={"content-type": "application/zip"})

    assert opened.status_code == 201, opened.text
    manifest = opened.json()["manifest"]
    assert (manifest["shared_by"], manifest["note"], manifest["source"]["agent"]) == ("Dana", "see this", "claude")
    package_id = manifest["package_id"]
    assert api.client.get("/api/packages").json()[0]["manifest"]["package_id"] == package_id
    page = api.client.get(f"/api/packages/{package_id}/messages")
    assert page.status_code == 200
    assert page.json()["total"] == manifest["counts"]["messages"] or page.json()["total"] > 0
    assert tree(api.home / ".claude") == before


def test_a_file_that_is_not_a_package_is_refused_with_the_reason(api_over_fixtures: Api) -> None:
    refused = api_over_fixtures.client.post("/api/packages", content=b"not a zip")

    assert (refused.status_code, refused.json()["code"]) == (422, "PACKAGE_INVALID")
    assert "zip" in refused.json()["detail"]


def test_a_changed_package_is_refused(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    original = a_package(api)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(original)) as source, zipfile.ZipFile(out, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            target.writestr(info, b"{}" if info.filename == "session.uir.json" else data)

    refused = api.client.post("/api/packages", content=out.getvalue())

    assert (refused.status_code, refused.json()["code"]) == (422, "PACKAGE_INVALID")


def test_an_unknown_package_is_not_found_and_an_id_cannot_climb_out(api_over_fixtures: Api) -> None:
    api = api_over_fixtures

    assert api.client.get("/api/packages/01J0000000000000000000000X").status_code == 404
    assert api.client.get("/api/packages/..%2F..%2Fetc").status_code == 404


def test_the_size_limit_stops_an_upload(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    api.services.settings.sharing.max_package_mb = 1

    refused = api.client.post("/api/packages", content=b"0" * 2 * 1024 * 1024)

    assert (refused.status_code, refused.json()["code"]) == (413, "PACKAGE_TOO_LARGE")


def test_the_clone_search_finds_a_local_folder_with_the_same_remote(api_over_fixtures: Api) -> None:
    import subprocess

    from tether.domain.uir import TextBlock, UIRMessage, UIRSession, UIRSource
    from tether.services.sharing import build_package, repo_info

    api = api_over_fixtures
    shared_from = api.home / "sharer"
    shared_from.mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "a@b.c"], ["config", "user.name", "D"]):
        subprocess.run(["git", *args], cwd=shared_from, check=True, capture_output=True)  # noqa: S603, S607
    subprocess.run(["git", "remote", "add", "origin", "git@github.com:acme/billing.git"], cwd=shared_from, check=True)  # noqa: S607
    (shared_from / "a").write_text("a")
    subprocess.run(["git", "add", "a"], cwd=shared_from, check=True)  # noqa: S607
    subprocess.run(["git", "commit", "-q", "-m", "x"], cwd=shared_from, check=True)  # noqa: S607
    now = datetime(2026, 12, 18, tzinfo=UTC)
    session = UIRSession(
        id="k",
        source=UIRSource(agent="claude", native_id="n"),
        cwd=str(shared_from),
        created_at=now,
        updated_at=now,
        messages=[UIRMessage(id="m", role="user", blocks=[TextBlock(text="hi")])],
    )
    package = build_package(session, shared_by="Dana", repo=repo_info(shared_from), now=now).content
    opened = api.client.post("/api/packages", content=package).json()
    mine = api.home / "projects" / "billing"
    subprocess.run(["git", "clone", "-q", str(shared_from), str(mine)], check=True)  # noqa: S603, S607
    subprocess.run(["git", "remote", "set-url", "origin", "https://github.com/acme/billing.git"], cwd=mine, check=True)  # noqa: S607
    api.services.settings.sharing.project_roots = [api.home / "projects"]

    found = api.client.get(f"/api/packages/{opened['manifest']['package_id']}/clones")

    assert found.status_code == 200, found.text
    body = found.json()
    assert [(c["path"], c["state"]) for c in body["clones"]] == [(str(mine), "same")]
    assert body["repo"]["remote_key"] == "github.com/acme/billing"


def test_an_opened_package_can_be_exported_like_a_session(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    package_id = api.client.post("/api/packages", content=a_package(api)).json()["manifest"]["package_id"]

    markdown = api.client.get(f"/api/packages/{package_id}/export")
    uir = api.client.get(f"/api/packages/{package_id}/export", params={"format": "uir"})

    assert markdown.status_code == uir.status_code == 200
    assert 'filename="' in markdown.headers["content-disposition"]
    assert markdown.headers["content-disposition"].endswith('.md"')
    assert uir.json()["messages"]
    assert api.client.get("/api/packages/01J0000000000000000000000X/export").status_code == 404
