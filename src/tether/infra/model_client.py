"""One request to a model provider, for the optional summary of a handoff (FR-SES-12, SDD 9.3).

This is the only code of Tether.ai that sends anything to another computer. The key is read from an environment variable
for each request: it is never stored, logged or put in a message, and neither is what the provider answers to a request
it refuses, because that can repeat a part of either. For the same reason no error here keeps the one it came from."""

import os
import re
import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from tether.infra.settings import HandoffSettings

if TYPE_CHECKING:
    import httpx2

ANTHROPIC_URL = "https://api.anthropic.com"
ANTHROPIC_MODEL = "claude-opus-5-6"
ANTHROPIC_KEY = "ANTHROPIC_API_KEY"
MAX_OUTPUT_TOKENS = 16_000
CONNECT_TIMEOUT_S = 10.0
_VARIABLE = re.compile(r"[A-Z_][A-Z0-9_]*")
_LOCAL = {"localhost", "127.0.0.1", "::1"}


class ModelCallFailed(Exception):
    """No summary came back. The message says why, in words for the person."""


@dataclass(frozen=True)
class Provider:
    """Where a request goes, as the settings have it."""

    name: str
    url: str
    model: str
    timeout_s: float
    key: str | None = field(default=None, repr=False)
    key_variable: str | None = None

    @property
    def is_local(self) -> bool:
        return urlsplit(self.url).hostname in _LOCAL

    @property
    def is_encrypted(self) -> bool:
        return self.url.startswith("https://")


def _key(settings: HandoffSettings) -> tuple[str | None, str | None]:
    variable = settings.api_key_env or (ANTHROPIC_KEY if settings.provider == "anthropic" else "")
    if not variable:
        return None, None
    if not _VARIABLE.fullmatch(variable):
        raise ModelCallFailed(
            "In [handoff], api_key_env must be the name of an environment variable in capital letters, such as "
            f"{ANTHROPIC_KEY}, and not the key itself."
        )
    key = os.environ.get(variable, "").strip()
    if not key:
        raise ModelCallFailed(f"The environment variable {variable} is not set where Tether.ai runs, so it has no key.")
    if not key.isascii() or not key.isprintable():
        raise ModelCallFailed(f"The key in {variable} has characters that a key cannot have.")
    return key, variable


def provider_of(settings: HandoffSettings) -> Provider:
    """The provider that is set up. Nothing is sent to find out."""
    is_anthropic = settings.provider == "anthropic"
    url = (settings.base_url or (ANTHROPIC_URL if is_anthropic else "")).rstrip("/")
    model = settings.model or (ANTHROPIC_MODEL if is_anthropic else "")
    if not url:
        raise ModelCallFailed(
            "In [handoff], set base_url to the address of the provider, such as http://localhost:11434/v1."
        )
    try:
        parts = urlsplit(url)
        good = parts.scheme in ("http", "https") and bool(parts.hostname) and parts.port != 0
    except ValueError:
        good = False
    if not good or parts.username or parts.password or parts.query or parts.fragment:
        raise ModelCallFailed(
            "In [handoff], base_url must be a plain http or https address, without a user name, a password or a query."
        )
    if not model:
        raise ModelCallFailed("In [handoff], set model to the name of the model to ask.")
    key, variable = _key(settings)
    return Provider(
        name="Anthropic" if is_anthropic else "OpenAI-compatible",
        url=url,
        model=model,
        timeout_s=settings.timeout_seconds,
        key=key,
        key_variable=variable,
    )


def _refused(provider: Provider, status: int) -> ModelCallFailed:
    host = urlsplit(provider.url).hostname
    if status in (401, 403):
        key = f"the key in {provider.key_variable}" if provider.key_variable else "a request without a key"
        why = f"it did not accept {key}"
    elif status == 402:
        why = "the account has no credit left"
    elif status == 404:
        why = f"it has no model “{provider.model}”, or base_url is not the right address"
    elif status in (400, 413, 422):
        why = "it did not accept the request; the text may be too long for the model (max_input_chars in [handoff])"
    elif status == 429:
        why = "too many requests, or a spending limit; try again later"
    elif 300 <= status < 400:
        why = "it answered with another address, and Tether.ai only sends to the one you confirmed"
    else:
        why = "it has a problem; try again later"
    return ModelCallFailed(f"{host} answered with {status}: {why}.")


def _too_slow(provider: Provider) -> ModelCallFailed:
    host = urlsplit(provider.url).hostname
    return ModelCallFailed(f"{host} did not finish within {provider.timeout_s:g} seconds.")


def _unreachable(provider: Provider) -> ModelCallFailed:
    return ModelCallFailed(f"{urlsplit(provider.url).hostname} could not be reached.")


_DECLINED = "The model declined to summarise this session."
_UNREADABLE = "The answer of the provider could not be read."
_CUT_OFF = "The model stopped before the summary was finished."


def _timeout(provider: Provider) -> "httpx2.Timeout":
    import httpx2

    return httpx2.Timeout(provider.timeout_s, connect=min(CONNECT_TIMEOUT_S, provider.timeout_s))


def _ask_anthropic(provider: Provider, instructions: str, text: str) -> str:
    import anthropic
    import httpx2

    deadline = time.monotonic() + provider.timeout_s
    # One confirmation is one request to one address, so nothing is sent again and no redirect is followed.
    http = anthropic.DefaultHttpxClient(follow_redirects=False)
    with anthropic.Anthropic(
        api_key=provider.key, base_url=provider.url, timeout=_timeout(provider), max_retries=0, http_client=http
    ) as client:
        try:
            with client.messages.stream(
                model=provider.model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=instructions,
                messages=[{"role": "user", "content": text}],
            ) as stream:
                whole = False
                for event in stream:
                    whole = event.type == "message_stop"
                    if time.monotonic() > deadline:
                        raise _too_slow(provider)
                if not whole:
                    raise ModelCallFailed(_UNREADABLE)
                message = stream.get_final_message()
        except (anthropic.APITimeoutError, httpx2.TimeoutException):
            raise _too_slow(provider) from None
        except (anthropic.APIConnectionError, httpx2.HTTPError):
            raise _unreachable(provider) from None
        except anthropic.APIStatusError as error:
            raise _refused(provider, error.status_code) from None
        except (anthropic.AnthropicError, ValueError):
            raise ModelCallFailed(_UNREADABLE) from None
    if message.stop_reason == "refusal":
        raise ModelCallFailed(_DECLINED)
    if message.stop_reason != "end_turn":
        raise ModelCallFailed(_CUT_OFF)
    return "".join(block.text for block in message.content if block.type == "text")


def _ask_compatible(provider: Provider, instructions: str, text: str) -> str:
    import httpx2

    body: dict[str, Any] = {
        "model": provider.model,
        "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": text}],
    }
    headers = {"Authorization": f"Bearer {provider.key}"} if provider.key else {}
    try:
        with httpx2.Client(timeout=_timeout(provider), follow_redirects=False) as client:
            answer = client.post(f"{provider.url}/chat/completions", json=body, headers=headers)
    except httpx2.TimeoutException:
        raise _too_slow(provider) from None
    except httpx2.HTTPError:
        raise _unreachable(provider) from None
    if answer.status_code != 200:
        raise _refused(provider, answer.status_code)
    try:
        choice = answer.json()["choices"][0]
        message, reason = choice["message"], choice.get("finish_reason")
        said, declined = message.get("content"), message.get("refusal")
    except (ValueError, LookupError, TypeError, AttributeError):
        raise ModelCallFailed(_UNREADABLE) from None
    if declined or reason == "content_filter":
        raise ModelCallFailed(_DECLINED)
    if reason == "length":
        raise ModelCallFailed(_CUT_OFF)
    return said if isinstance(said, str) else ""


def ask(provider: Provider, instructions: str, text: str) -> str:
    """What the model answers to `text`. Raises ModelCallFailed when there is no whole answer."""
    call = _ask_anthropic if provider.name == "Anthropic" else _ask_compatible
    said = call(provider, instructions, text).strip()
    if not said:
        raise ModelCallFailed("The model answered with nothing.")
    return said
