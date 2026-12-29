"""A brief written by a model (FR-SES-12, SDD 9.3): what would be sent and where, and the one request that sends it.

`prepare` sends nothing. It says exactly what a request would carry and gives it a fingerprint. `summarise` makes the
request only with that fingerprint, so what goes out is what the person saw and said yes to: another text to hide,
another provider or a session that went on in the meantime asks again."""

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from tether.domain import handoff
from tether.domain.session import SessionMeta
from tether.domain.sharing import TextCount
from tether.domain.uir import UIRSession
from tether.engine.guards import PlanRefused
from tether.infra.model_client import ModelCallFailed, Provider, ask, provider_of
from tether.services.hiding import TextHider
from tether.services.reader import SessionUnreadable

if TYPE_CHECKING:
    from tether.services.container import Services


@dataclass(frozen=True)
class Offer:
    """The provider that is set up, for a button: nothing is read or sent for it."""

    url: str
    model: str
    problem: str | None = None
    """Why it cannot be asked, such as a key that is not there."""


@dataclass(frozen=True)
class Request:
    provider: Provider
    text: str = field(repr=False)
    left_out: int
    """Messages that did not fit."""
    found: list[TextCount]
    """One count for each text to hide, in the order they were given."""
    session: UIRSession = field(repr=False)

    @property
    def characters(self) -> int:
        """All the text that is sent, the instructions to the model included."""
        return len(handoff.INSTRUCTIONS) + len(self.text)

    @property
    def confirm(self) -> str:
        sent = [self.provider.name, self.provider.url, self.provider.model, handoff.INSTRUCTIONS, self.text]
        return hashlib.sha256(json.dumps(sent).encode()).hexdigest()


@dataclass(frozen=True)
class Summary:
    text: str
    problem: str | None = None
    """Why the model wrote nothing. Then `text` is the brief the rules make, so the work can go on."""


def offer(services: "Services") -> Offer | None:
    settings = services.settings.handoff
    if settings.summariser != "model":
        return None
    try:
        provider = provider_of(settings)
    except ModelCallFailed as error:
        return Offer(url="", model=settings.model, problem=str(error))
    return Offer(url=provider.url, model=provider.model)


def prepare(services: "Services", meta: SessionMeta, hide: Iterable[str] = ()) -> Request:
    """What a request about this session would carry. Nothing is sent."""
    settings = services.settings.handoff
    if settings.summariser != "model":
        raise PlanRefused(
            "UNSUPPORTED",
            'No model is set up for this. In config.toml, set summariser = "model" under [handoff], and the provider.',
        )
    try:
        provider = provider_of(settings)
    except ModelCallFailed as error:
        raise PlanRefused("UNSUPPORTED", str(error)) from error
    try:
        session = services.reader.read(meta)
    except SessionUnreadable as error:
        raise PlanRefused("SESSION_UNREADABLE", str(error)) from error
    hider = TextHider(hide)
    text, left_out = handoff.conversation(
        session, settings.max_input_chars - len(handoff.INSTRUCTIONS), hider.hide_text
    )
    if hider.missed(text):
        raise PlanRefused("UNSUPPORTED", "A text to hide is still in what would be sent, so nothing can be sent.")
    return Request(provider=provider, text=text, left_out=left_out, found=hider.counts, session=session)


def summarise(services: "Services", meta: SessionMeta, hide: Iterable[str], confirm: str) -> Summary:
    """The brief a model writes, or the one of the rules when it writes none. `confirm` is the fingerprint of the
    request the person said yes to."""
    request = prepare(services, meta, hide)
    if request.confirm != confirm:
        raise PlanRefused(
            "HASH_CONFLICT", "What would be sent is not what you looked at any more, so nothing was sent. Look again."
        )
    try:
        said = ask(request.provider, handoff.INSTRUCTIONS, request.text)
    except ModelCallFailed as error:
        return Summary(handoff.brief(request.session, meta.title), str(error))
    return Summary(handoff.written_by_model(request.session, meta.title, said))
