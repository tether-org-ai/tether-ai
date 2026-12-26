"""A page that meets a damaged index starts its repair and says so (SDD 11.5)."""

import time

from tests.api.conftest import Api
from tests.damage import damage_table


def test_a_request_that_meets_damage_starts_the_repair(api_over_fixtures: Api) -> None:
    api = api_over_fixtures
    before = api.client.get("/api/sessions").json()["total"]
    damage_table(api.services.data.index_db, "sessions")

    answer = api.client.get("/api/sessions")

    assert (answer.status_code, answer.json()["code"]) == (503, "INDEX_REBUILDING")
    deadline = time.monotonic() + 10
    while (again := api.client.get("/api/sessions")).status_code != 200 or again.json()["total"] != before:
        assert time.monotonic() < deadline, again.text
        time.sleep(0.05)
