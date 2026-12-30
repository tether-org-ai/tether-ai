import re
from pathlib import Path

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.api.errors import PROBLEM_JSON
from tether.api.readonly import write_looking_routes
from tether.infra import history_db
from tether.infra.settings import Settings
from tether.services.container import build_services

pytestmark = pytest.mark.usefixtures("gate_open")


def make_app(tmp_path: Path, *, read_only: bool) -> TestClient:
    settings = Settings(home=tmp_path / "h", read_only=read_only, enable_writes=True)
    services = build_services(settings, Registry())
    history_db.migrate(services.data.history_db, "0.0.0")
    app = create_app(web_dist=None, services=services, start_background=False)
    reads = APIRouter()
    reads.add_api_route("/probe-read", lambda: {"read": True}, methods=["GET"])
    app.include_router(reads, prefix="/api")
    return TestClient(app, base_url="http://localhost")


WRITES = [
    ("/api/plans/teleport", "UNSUPPORTED"),
    ("/api/plans/p1/apply", "NOT_FOUND"),
    ("/api/operations/o1/undo", "NOT_FOUND"),
]


@pytest.mark.parametrize(("path", "_answer"), WRITES)
def test_write_routes_answer_403_in_read_only_mode(tmp_path: Path, path: str, _answer: str) -> None:
    response = make_app(tmp_path, read_only=True).post(path)
    assert response.status_code == 403
    assert response.headers["content-type"].startswith(PROBLEM_JSON)
    assert response.json()["code"] == "READ_ONLY_MODE"


@pytest.mark.parametrize(("path", "answer"), WRITES)
def test_write_routes_reach_their_handler_when_the_server_is_not_read_only(
    tmp_path: Path, path: str, answer: str
) -> None:
    assert make_app(tmp_path, read_only=False).post(path).json()["code"] == answer


def test_reads_work_in_read_only_mode(tmp_path: Path) -> None:
    client = make_app(tmp_path, read_only=True)
    assert client.get("/api/probe-read").json() == {"read": True}
    assert client.get("/api/health").status_code == 200


def not_blocked(client: TestClient) -> list[str]:
    """Call every write-looking route; return those that do not answer 403 READ_ONLY_MODE."""
    app: FastAPI = client.app  # type: ignore[assignment]
    missed = []
    for method, path in write_looking_routes(app):
        url = re.sub(r"\{[^}]+\}", "x", path)
        response = client.request(method, url)
        if not (response.status_code == 403 and response.json().get("code") == "READ_ONLY_MODE"):
            missed.append(f"{method} {path} -> {response.status_code}")
    return missed


def test_every_write_looking_route_in_the_route_table_is_blocked(tmp_path: Path) -> None:
    client = make_app(tmp_path, read_only=True)
    assert write_looking_routes(client.app) == [  # type: ignore[arg-type]
        ("DELETE", "/api/sync/{kind}/{name}"),
        ("GET", "/api/batches/{batch_id}"),
        ("GET", "/api/plans/{plan_id}"),
        ("POST", "/api/batches/{batch_id}/apply"),
        ("POST", "/api/batches/{batch_id}/undo"),
        ("POST", "/api/batches/{kind}"),
        ("POST", "/api/operations/{operation_id}/undo"),
        ("POST", "/api/packages"),
        ("POST", "/api/plans/{kind}"),
        ("POST", "/api/plans/{plan_id}/apply"),
        ("POST", "/api/sessions/{key}/handoff/model"),
        ("POST", "/api/sessions/{key}/share"),
        ("PUT", "/api/sync/{kind}/{name}"),
    ]
    assert not_blocked(client) == []


def test_the_check_catches_a_write_route_declared_on_a_plain_router(tmp_path: Path) -> None:
    client = make_app(tmp_path, read_only=True)
    plain = APIRouter()
    plain.add_api_route("/plans/{kind}/preview", lambda kind: {}, methods=["POST"])
    plain.add_api_route("/auth/setup", lambda: {}, methods=["POST"])
    plain.add_api_route("/sessions/{key}", lambda key: {}, methods=["GET"])
    client.app.include_router(plain, prefix="/api")  # type: ignore[attr-defined]
    missed = not_blocked(client)
    assert [m.split(" -> ")[0] for m in missed] == [
        "POST /api/plans/{kind}/preview",
    ]
