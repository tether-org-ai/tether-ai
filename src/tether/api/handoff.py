"""The brief of a session as text, to read and edit before a plan is built (FR-SES-12, SDD 11.3). Nothing is written:
`POST /api/plans/handoff` is what makes a session or a file of it."""

from fastapi import APIRouter
from pydantic import BaseModel

from tether.api.deps import ServicesDep
from tether.api.plans import answered
from tether.services import handoff_plans
from tether.services.writes import WriteContext

router = APIRouter(tags=["sessions"])


class Brief(BaseModel):
    text: str
    """Markdown, at most 8,000 characters."""


@router.post("/sessions/{key}/handoff")
def write_brief(key: str, services: ServicesDep) -> Brief:
    """The brief the rules make of this session, on this computer."""
    with answered(services.settings):
        return Brief(text=handoff_plans.brief_of(services, WriteContext(services).session(key)))
