import sqlite3
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from tests.adapters.fakes import FakeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.api.app import create_app
from tether.api.deps import IndexDep, ServicesDep
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.container import Services, build_services

pytestmark = pytest.mark.usefixtures("gate_open")


def make_services(tmp_path: Path) -> Services:
    settings = Settings(home=tmp_path / "tether-home")
    adapter = FakeAdapter(tmp_path)
    registry = Registry(adapters={"fake": LoadedAdapter("fake", adapter, set(adapter.capabilities))})
    return build_services(settings, registry)


def test_building_services_makes_the_data_folder_and_an_index(tmp_path: Path) -> None:
    services = make_services(tmp_path)
    assert services.data.root == tmp_path / "tether-home"
    assert services.data.index_db.is_file()
    with services.index() as conn:
        assert conn.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
    assert list(services.registry.adapters) == ["fake"]


def test_a_dev_home_reaches_the_adapters_and_disabled_adapters_are_skipped(tmp_path: Path, monkeypatch: Any) -> None:
    calls: list[tuple[list[str], Path | None]] = []

    def fake_load(*, disabled: list[str], home: Path | None, extra: Any) -> Registry:
        calls.append((disabled, home))
        return Registry()

    monkeypatch.setattr("tether.services.container.adapter_registry.load", fake_load)
    settings = Settings(
        home=tmp_path / "h",
        dev_home=tmp_path / "dev",
        adapters={"cursor": {"enabled": False}, "codex": {"enabled": True}},  # type: ignore[dict-item]
    )
    build_services(settings)
    assert calls == [(["cursor"], tmp_path / "dev")]
    build_services(Settings(home=tmp_path / "h2"))
    assert calls[1] == ([], None), "no dev home means the adapters use the real home"


def test_routes_get_services_and_an_index_connection_through_dependencies(tmp_path: Path) -> None:
    services = make_services(tmp_path)
    app = create_app(web_dist=None, services=services, start_background=False)
    router = APIRouter()
    seen: dict[str, Any] = {}

    @router.get("/probe")
    def probe(s: ServicesDep, conn: IndexDep) -> dict[str, Any]:
        seen["services"], seen["conn"] = s, conn
        seen["thread"] = threading.get_ident()
        return {
            "adapters": sorted(s.registry.adapters),
            "sessions": conn.execute("SELECT count(*) FROM sessions").fetchone()[0],
        }

    app.include_router(router, prefix="/api")
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/api/probe").json() == {"adapters": ["fake"], "sessions": 0}
    assert seen["services"] is services
    try:
        seen["conn"].execute("SELECT 1")
    except sqlite3.ProgrammingError:
        pass
    else:  # pragma: no cover
        raise AssertionError("the request's connection should be closed after the response")


def test_each_request_gets_its_own_connection(tmp_path: Path) -> None:
    services = make_services(tmp_path)
    app = create_app(web_dist=None, services=services, start_background=False)
    router = APIRouter()
    ids: list[int] = []

    @router.get("/probe")
    def probe(conn: IndexDep) -> dict[str, int]:
        ids.append(id(conn))
        return {}

    app.include_router(router, prefix="/api")
    with TestClient(app, base_url="http://localhost") as client:
        client.get("/api/probe")
        client.get("/api/probe")
    assert len(ids) == 2


def test_a_scanner_for_a_background_thread_has_its_own_connection(tmp_path: Path) -> None:
    services = make_services(tmp_path)
    result: dict[str, Any] = {}

    def work() -> None:
        scanner = services.new_scanner()
        try:
            result["report"] = scanner.scan_all()
        finally:
            scanner.conn.close()

    thread = threading.Thread(target=work)
    thread.start()
    thread.join(10)
    assert result["report"].failures == []


def test_a_request_connection_can_be_used_from_another_thread_than_the_one_that_opened_it(tmp_path: Path) -> None:
    """FastAPI opens a dependency in one worker thread and runs the endpoint in another: both must work."""
    services = make_services(tmp_path)
    history_db.migrate(services.data.history_db, "0.0.0")
    failures: list[BaseException] = []

    def use(conn: sqlite3.Connection, sql: str) -> None:
        try:
            conn.execute(sql).fetchone()
        except BaseException as error:
            failures.append(error)

    with services.index() as index, services.history() as history:
        for conn, sql in ((index, "SELECT count(*) FROM sessions"), (history, "SELECT count(*) FROM admin")):
            thread = threading.Thread(target=use, args=(conn, sql))
            thread.start()
            thread.join(10)
    assert failures == []


def test_history_connections_belong_to_the_caller_and_return_named_columns(tmp_path: Path) -> None:
    services = make_services(tmp_path)
    history_db.migrate(services.data.history_db, "0.0.0")
    with services.history() as conn:
        row = conn.execute("SELECT count(*) AS n FROM admin").fetchone()
        assert row["n"] == 0
    try:
        conn.execute("SELECT 1")
    except sqlite3.ProgrammingError:
        pass
    else:  # pragma: no cover
        raise AssertionError("closed after the block")
