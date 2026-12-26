"""Browse the folders of this computer to pick the one a shared session belongs to (FR-SHR-05)."""

from pathlib import Path

import pytest

from tests.api.conftest import Api
from tests.engine.test_snapshot import tree
from tether.infra.settings import HomeMap

pytestmark = pytest.mark.usefixtures("gate_open")


def make(home: Path) -> None:
    for folder in ("work/billing/src", "work/Api", "work/.hidden", "empty"):
        (home / folder).mkdir(parents=True)
    (home / "work" / "notes.txt").write_text("not a folder")


def test_it_lists_the_folders_in_a_folder_by_name_without_files_or_hidden_ones(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    make(api.home)
    before = tree(api.home)

    answer = api.client.get("/api/folders", params={"path": str(api.home / "work")})

    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert (body["path"], body["parent"]) == (str(api.home / "work"), str(api.home))
    assert body["folders"] == [
        {"name": "Api", "path": str(api.home / "work" / "Api")},
        {"name": "billing", "path": str(api.home / "work" / "billing")},
    ]
    assert tree(api.home) == before


def test_it_starts_in_the_home_folder(api_over_fixtures: Api, monkeypatch: pytest.MonkeyPatch) -> None:
    api = api_over_fixtures
    make(api.home)
    api.services.settings.dev_home = api.home

    body = api.client.get("/api/folders").json()

    assert body["path"] == str(api.home)
    assert {"work", "empty"} <= {f["name"] for f in body["folders"]}


def test_the_top_folder_has_no_parent(api_over_fixtures: Api) -> None:
    body = api_over_fixtures.client.get("/api/folders", params={"path": "/"}).json()

    assert (body["path"], body["parent"]) == ("/", None)


@pytest.mark.parametrize(("path", "code"), [("not/absolute", "INVALID_REQUEST"), ("/no/such/folder/here", "NOT_FOUND")])
def test_a_folder_that_cannot_be_listed_is_refused(api_over_fixtures: Api, path: str, code: str) -> None:
    answer = api_over_fixtures.client.get("/api/folders", params={"path": path})

    assert answer.json()["code"] == code


def test_a_file_is_not_a_folder(api_over_fixtures: Api) -> None:
    make(api_over_fixtures.home)

    answer = api_over_fixtures.client.get(
        "/api/folders", params={"path": str(api_over_fixtures.home / "work" / "notes.txt")}
    )

    assert answer.json()["code"] == "NOT_FOUND"


def test_in_a_container_it_shows_the_hosts_paths_and_stays_in_the_mounted_home(
    api_over_fixtures: Api, tmp_path: Path
) -> None:
    api = api_over_fixtures
    make(api.home)
    (tmp_path / "outside" / "secret").mkdir(parents=True)
    (api.home / "work" / "escape").symlink_to(tmp_path / "outside")
    api.services.settings.home_map = HomeMap(Path("/home/me"), api.home)

    start = api.client.get("/api/folders").json()
    work = api.client.get("/api/folders", params={"path": "/home/me/work"}).json()

    assert (start["path"], start["parent"]) == ("/home/me", None)
    assert (work["path"], work["parent"]) == ("/home/me/work", "/home/me")
    assert [f["path"] for f in work["folders"]] == ["/home/me/work/Api", "/home/me/work/billing"]
    for outside in ("/etc", "/home/me/../../etc", "/home/me/work/escape", str(api.home)):
        assert api.client.get("/api/folders", params={"path": outside}).json()["code"] == "NOT_FOUND", outside
