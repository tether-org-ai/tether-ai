"""A session is in use when its own file changed in the last 20 seconds (FR-SES-01)."""

import os
import time
from pathlib import Path

from tests.api.conftest import Api
from tether.services.in_use import IN_USE_SECONDS


def transcripts(api: Api) -> dict[str, Path]:
    """The transcript of every session the list knows, all made old enough to be out of use."""
    found: dict[str, Path] = {}
    for item in api.client.get("/api/sessions", params={"archived": True}).json()["items"]:
        detail = api.client.get(f"/api/sessions/{item['key']}").json()
        path = next(Path(s["path"]).expanduser() for s in detail["sources"] if s["role"] == "transcript")
        written(path, 3600)
        found[item["key"]] = path
    return found


def written(path: Path, seconds_ago: float) -> None:
    moment = time.time() - seconds_ago
    os.utime(path, (moment, moment))


def in_use(api: Api) -> list[str]:
    response = api.client.get("/api/sessions/in-use")
    assert response.status_code == 200, response.text
    keys: list[str] = response.json()["keys"]
    return keys


def shown_live(api: Api) -> list[str]:
    return [i["key"] for i in api.client.get("/api/sessions").json()["items"] if i["live"]]


def test_a_session_written_in_the_last_20_seconds_is_in_use_without_a_scan(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    files = transcripts(api)
    assert in_use(api) == []
    assert shown_live(api) == []
    key = api.client.get("/api/sessions").json()["items"][0]["key"]

    assert IN_USE_SECONDS == 20
    written(files[key], 15)
    assert in_use(api) == [key]
    assert shown_live(api) == [key]
    assert api.client.get(f"/api/sessions/{key}").json()["live"] is True

    written(files[key], 21)
    assert in_use(api) == []
    assert shown_live(api) == []
    assert api.client.get(f"/api/sessions/{key}").json()["live"] is False


def test_an_archived_session_and_one_whose_file_is_gone_are_not_in_use(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    files = transcripts(api)
    shown = {i["key"] for i in api.client.get("/api/sessions").json()["items"]}
    archived = next(key for key in files if key not in shown)
    written(files[archived], 0)
    files[next(iter(shown))].unlink()
    assert in_use(api) == []
    assert len(api.client.get("/api/sessions").json()["items"]) == len(shown), "the list still opens"


def test_it_needs_a_sign_in(api_over_fixtures: Api) -> None:
    api_over_fixtures.client.cookies.clear()
    assert api_over_fixtures.client.get("/api/sessions/in-use").status_code == 401
