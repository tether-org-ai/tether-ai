"""The one request that leaves this computer: where it goes, what is in it, and what is said when it fails."""

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.model_server import ModelServer, model_server

from tether.infra.logs import LOG_FILE, configure_logging
from tether.infra.model_client import ModelCallFailed, ask, provider_of
from tether.infra.settings import HandoffSettings

KEY = "planted" * 3
TEXT = "the words of the session"
KINDS = ["anthropic", "openai-compatible"]


@pytest.fixture
def server() -> Iterator[ModelServer]:
    with model_server() as found:
        yield found


@pytest.fixture(autouse=True)
def keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_MODEL_KEY", KEY)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "another")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "another")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:1")


def setup(kind: str, url: str, **more: Any) -> HandoffSettings:
    values = {"summariser": "model", "provider": kind, "model": "m-1", "api_key_env": "TEST_MODEL_KEY", "base_url": url}
    return HandoffSettings.model_validate({**values, **more})


@pytest.mark.parametrize("kind", KINDS)
def test_the_request_goes_to_the_address_in_the_settings_with_the_key_named_there(
    server: ModelServer, kind: str
) -> None:
    assert ask(provider_of(setup(kind, server.url)), "Summarise.", TEXT) == server.text

    ((path, headers, body),) = server.requests
    assert body["model"] == "m-1"
    assert body["messages"][-1] == {"role": "user", "content": TEXT}
    assert KEY in " ".join(headers.values())
    assert "another" not in " ".join(headers.values())
    if kind == "anthropic":
        assert (path, body["system"]) == ("/v1/messages", "Summarise.")
    else:
        assert (path, body["messages"][0]) == ("/chat/completions", {"role": "system", "content": "Summarise."})


def test_a_local_server_needs_no_key_and_is_sent_none(server: ModelServer) -> None:
    provider = provider_of(setup("openai-compatible", f"{server.url}/v1/", api_key_env=""))
    ask(provider, "Summarise.", TEXT)
    assert provider.is_local
    assert server.requests[0][0] == "/v1/chat/completions"
    assert "authorization" not in server.requests[0][1]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("status", [302, 307, 400, 401, 402, 404, 429, 500, 529])
def test_a_refused_request_is_sent_once_and_the_answer_is_not_repeated(
    server: ModelServer, kind: str, status: int
) -> None:
    server.status = status
    with pytest.raises(ModelCallFailed, match=str(status)) as failed:
        ask(provider_of(setup(kind, server.url)), "Summarise.", TEXT)
    assert len(server.requests) == 1
    assert KEY not in str(failed.value)
    assert TEXT not in str(failed.value)


@pytest.mark.parametrize("kind", KINDS)
def test_a_slow_provider_is_given_up_on(server: ModelServer, kind: str) -> None:
    server.delay_s = 2
    with pytest.raises(ModelCallFailed, match="within 1 seconds"):
        ask(provider_of(setup(kind, server.url, timeout_seconds=1)), "Summarise.", TEXT)
    assert len(server.requests) == 1


@pytest.mark.parametrize("kind", KINDS)
def test_a_provider_that_is_not_there(kind: str) -> None:
    with pytest.raises(ModelCallFailed, match="could not be reached"):
        ask(provider_of(setup(kind, "http://127.0.0.1:1")), "Summarise.", TEXT)


@pytest.mark.parametrize(
    ("kind", "stop", "said"),
    [
        ("anthropic", "refusal", "declined"),
        ("anthropic", "max_tokens", "stopped before"),
        ("openai-compatible", "content_filter", "declined"),
        ("openai-compatible", "length", "stopped before"),
    ],
)
def test_an_answer_that_is_not_whole_is_no_summary(server: ModelServer, kind: str, stop: str, said: str) -> None:
    server.stop = stop
    with pytest.raises(ModelCallFailed, match=said):
        ask(provider_of(setup(kind, server.url)), "Summarise.", TEXT)


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("body", [b"", b"<html>", b"[]", b'{"choices": [{"message": null}]}'])
def test_an_answer_that_is_something_else(server: ModelServer, kind: str, body: bytes) -> None:
    server.body = body
    with pytest.raises(ModelCallFailed):
        ask(provider_of(setup(kind, server.url)), "Summarise.", TEXT)


@pytest.mark.parametrize("kind", KINDS)
def test_a_connection_that_breaks_in_the_middle(server: ModelServer, kind: str) -> None:
    server.breaks = True
    with pytest.raises(ModelCallFailed):
        ask(provider_of(setup(kind, server.url)), "Summarise.", TEXT)
    assert len(server.requests) == 1


@pytest.mark.parametrize("kind", KINDS)
def test_an_empty_answer_is_no_summary(server: ModelServer, kind: str) -> None:
    server.text = "  \n"
    with pytest.raises(ModelCallFailed, match="nothing"):
        ask(provider_of(setup(kind, server.url)), "Summarise.", TEXT)


@pytest.mark.parametrize("kind", KINDS)
def test_the_key_and_the_text_are_in_no_log(
    server: ModelServer, kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    configure_logging("DEBUG", tmp_path)
    try:
        provider = provider_of(setup(kind, server.url))
        logging.getLogger("tether.test").debug("asking %r", provider)
        ask(provider, "Summarise.", TEXT)
        server.status = 401
        try:
            ask(provider, "Summarise.", TEXT)
        except ModelCallFailed:
            logging.getLogger("tether.test").exception("failed")
    finally:
        configure_logging("WARNING", None)
    log = (tmp_path / LOG_FILE).read_text()
    assert "asking" in log
    assert "answered with 401" in log
    assert KEY not in log
    assert TEXT not in log


def test_what_anthropic_needs_is_the_key_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = provider_of(HandoffSettings(summariser="model"))
    assert (provider.url, provider.key_variable) == ("https://api.anthropic.com", "ANTHROPIC_API_KEY")
    assert provider.is_encrypted
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(ModelCallFailed, match="ANTHROPIC_API_KEY is not set"):
        provider_of(HandoffSettings(summariser="model"))


@pytest.mark.parametrize(
    ("changed", "said"),
    [
        ({"base_url": ""}, "set base_url"),
        ({"base_url": "ftp://models.test"}, "plain http or https"),
        ({"base_url": f"https://me:{KEY}@models.test"}, "plain http or https"),
        ({"base_url": f"https://models.test/v1?key={KEY}"}, "plain http or https"),
        ({"base_url": "http://[::1"}, "plain http or https"),
        ({"model": ""}, "set model"),
        ({"api_key_env": KEY}, "not the key itself"),
        ({"api_key_env": "NOT_SET_ANYWHERE"}, "NOT_SET_ANYWHERE is not set"),
    ],
)
def test_settings_that_cannot_work_are_explained_without_repeating_a_key(changed: dict[str, str], said: str) -> None:
    with pytest.raises(ModelCallFailed, match=said) as failed:
        provider_of(setup("openai-compatible", "https://models.test/v1", **changed))
    assert KEY not in str(failed.value)
