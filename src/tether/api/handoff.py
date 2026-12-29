"""The brief of a session as text, to read and edit before a plan is built (FR-SES-12, SDD 11.3). Nothing is written:
`POST /api/plans/handoff` is what makes a session or a file of it.

A model can write it when the person set one up. That takes two requests: `.../model/check` says what would be sent and
where, and only `.../model` sends it, with the fingerprint the first one gave."""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from tether.api.deps import ServicesDep
from tether.api.plans import answered
from tether.api.readonly import file_router
from tether.domain.sharing import MAX_HIDDEN_TEXTS, HiddenText, TextCount
from tether.services import handoff_plans, summaries
from tether.services.writes import WriteContext

router = APIRouter(tags=["sessions"])
sends = file_router(tags=["sessions"])


class ModelOffer(BaseModel):
    url: str
    model: str
    problem: str | None
    """Why the model cannot be asked, or null when it can."""


class Brief(BaseModel):
    text: str
    """Markdown, at most 8,000 characters."""
    model: ModelOffer | None = None
    """The model that could write it instead, when one is set up."""


class ModelCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    hide_texts: list[HiddenText] = Field(default_factory=list, max_length=MAX_HIDDEN_TEXTS)


class ModelCheck(BaseModel):
    provider: str
    url: str
    """The address the text would go to."""
    model: str
    is_local: bool
    """The address is this computer."""
    is_encrypted: bool
    characters: int
    left_out: int
    """Messages in the middle of the session that did not fit."""
    found: list[TextCount]
    """One count for each text to hide, in the order they were sent."""
    confirm: str
    """Send this back to say yes to exactly this."""


class ModelIn(ModelCheckIn):
    confirm: str = Field(min_length=64, max_length=64)


class ModelBrief(BaseModel):
    text: str
    problem: str | None
    """Why the model wrote nothing, or null when it did. Then the text is the brief the rules make."""


@router.post("/sessions/{key}/handoff")
def write_brief(key: str, services: ServicesDep) -> Brief:
    """The brief the rules make of this session, on this computer."""
    with answered(services.settings):
        text = handoff_plans.brief_of(services, WriteContext(services).session(key))
    found = summaries.offer(services)
    model = ModelOffer(url=found.url, model=found.model, problem=found.problem) if found else None
    return Brief(text=text, model=model)


@router.post("/sessions/{key}/handoff/model/check")
def check_model(key: str, body: ModelCheckIn, services: ServicesDep) -> ModelCheck:
    """What would be sent to the model, and where. Nothing is sent."""
    with answered(services.settings):
        request = summaries.prepare(services, WriteContext(services).session(key), body.hide_texts)
    return ModelCheck(
        provider=request.provider.name,
        url=request.provider.url,
        model=request.provider.model,
        is_local=request.provider.is_local,
        is_encrypted=request.provider.is_encrypted,
        characters=request.characters,
        left_out=request.left_out,
        found=request.found,
        confirm=request.confirm,
    )


@sends.post("/sessions/{key}/handoff/model")
def ask_model(key: str, body: ModelIn, services: ServicesDep) -> ModelBrief:
    """Send the session to the model that is set up, once, and give back the brief it writes. When it writes none, the
    answer has the brief of the rules and says why."""
    with answered(services.settings):
        meta = WriteContext(services).session(key)
        written = summaries.summarise(services, meta, body.hide_texts, body.confirm)
    return ModelBrief(text=written.text, problem=written.problem)
