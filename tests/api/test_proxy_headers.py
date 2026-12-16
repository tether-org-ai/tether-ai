from pathlib import Path

import pytest
from fastapi import APIRouter, Request
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tether.adapters.registry import Registry
from tether.api.app import create_app
from tether.api.security import client_behind_proxies, client_ip, is_secure
from tether.infra.settings import ServerSettings, Settings
from tether.services.container import build_services

pytestmark = pytest.mark.usefixtures("gate_open")

PROXY = ("10.0.0.5", 4321)
OUTSIDER = ("203.0.113.50", 4321)


def make_client(
    tmp_path: Path, *, peer: tuple[str, int], trusted: list[str], allowed_hosts: list[str] | None = None
) -> TestClient:
    settings = Settings(
        home=tmp_path / "h",
        server={"trusted_proxies": trusted, "allowed_hosts": allowed_hosts or []},  # type: ignore[arg-type]
    )
    app = create_app(web_dist=None, services=build_services(settings, Registry()), start_background=False)
    router = APIRouter()

    @router.get("/who")
    def who(request: Request) -> dict[str, object]:
        return {"client": client_ip(request), "secure": is_secure(request), "scheme": request.url.scheme}

    router.add_api_route("/who", who, methods=["POST"])
    app.include_router(router, prefix="/api")
    return TestClient(app, base_url="http://localhost", client=peer)


FORWARD = {"X-Forwarded-For": "198.51.100.7", "X-Forwarded-Proto": "https"}


def test_headers_from_an_address_that_is_not_a_trusted_proxy_are_ignored(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=OUTSIDER, trusted=["10.0.0.0/8"])
    assert client.get("/api/who", headers=FORWARD).json() == {
        "client": "203.0.113.50",
        "secure": False,
        "scheme": "http",
    }


def test_with_no_trusted_proxies_nothing_is_trusted_even_from_localhost(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=("127.0.0.1", 1), trusted=[])
    assert client.get("/api/who", headers=FORWARD).json()["client"] == "127.0.0.1"


def test_a_trusted_proxy_sets_the_client_address_and_the_scheme(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"])
    assert client.get("/api/who", headers=FORWARD).json() == {
        "client": "198.51.100.7",
        "secure": True,
        "scheme": "https",
    }


def test_a_single_address_entry_works_as_well_as_a_network(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.5"])
    assert client.get("/api/who", headers=FORWARD).json()["client"] == "198.51.100.7"
    other = make_client(tmp_path, peer=("10.0.0.6", 1), trusted=["10.0.0.5"])
    assert other.get("/api/who", headers=FORWARD).json()["client"] == "10.0.0.6"


def test_a_spoofed_left_hand_entry_is_ignored_the_rightmost_untrusted_one_wins(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"])
    chain = "1.2.3.4, 203.0.113.7, 10.0.0.9"
    assert client.get("/api/who", headers={"X-Forwarded-For": chain}).json()["client"] == "203.0.113.7"


def test_several_header_lines_count_as_one_chain(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"])
    response = client.get("/api/who", headers=[("X-Forwarded-For", "1.2.3.4"), ("X-Forwarded-For", "203.0.113.7")])
    assert response.json()["client"] == "203.0.113.7"


def test_a_chain_of_only_our_proxies_gives_its_first_address(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"])
    assert client.get("/api/who", headers={"X-Forwarded-For": "10.1.1.1, 10.2.2.2"}).json()["client"] == "10.1.1.1"


def test_an_entry_that_is_not_an_address_makes_the_header_untrustworthy(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"])
    for bad in ("not-an-ip", "1.2.3.4, <script>", "unknown"):
        assert client.get("/api/who", headers={"X-Forwarded-For": bad}).json()["client"] == "10.0.0.5", bad


def test_ipv6_clients_and_proxies(tmp_path: Path) -> None:
    client = make_client(tmp_path, peer=("fd00::5", 1), trusted=["fd00::/8"])
    response = client.get("/api/who", headers={"X-Forwarded-For": "2001:db8::7, [fd00::9]"})
    assert response.json()["client"] == "2001:db8::7"


@pytest.mark.parametrize(("value", "secure"), [("https", True), ("HTTPS", True), ("http", False), ("gopher", False)])
def test_only_http_and_https_are_taken_as_the_scheme(tmp_path: Path, value: str, secure: bool) -> None:
    client = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"])
    assert client.get("/api/who", headers={"X-Forwarded-Proto": value}).json()["secure"] is secure


def test_the_origin_check_follows_the_scheme_a_trusted_proxy_reports(tmp_path: Path) -> None:
    hosts = ["tether.lan"]
    headers = {"Host": "tether.lan", "Origin": "https://tether.lan", "X-Forwarded-Proto": "https"}
    behind = make_client(tmp_path, peer=PROXY, trusted=["10.0.0.0/8"], allowed_hosts=hosts)
    assert behind.post("/api/who", headers=headers).status_code == 200
    spoofed = make_client(tmp_path, peer=OUTSIDER, trusted=["10.0.0.0/8"], allowed_hosts=hosts)
    assert spoofed.post("/api/who", headers=headers).status_code == 403, "an outsider cannot claim https"


def test_the_helpers_when_there_is_no_client() -> None:
    request = Request({"type": "http", "headers": [], "scheme": "http"})
    assert client_ip(request) == "unknown"
    assert client_behind_proxies("10.0.0.5", "", ()) == "10.0.0.5"


def test_trusted_proxies_must_be_addresses_or_networks() -> None:
    assert ServerSettings(trusted_proxies=["10.0.0.5", "172.18.0.0/16", "fd00::/8"]).trusted_proxies
    with pytest.raises(ValidationError, match="not an IP address or network"):
        ServerSettings(trusted_proxies=["proxy.lan"])
