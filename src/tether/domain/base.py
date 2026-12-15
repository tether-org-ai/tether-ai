"""Base class for every domain model."""

from pydantic import BaseModel, ConfigDict


class Model(BaseModel):
    """Immutable, strict-by-default model. Unknown fields are refused, so a typo never passes silently."""

    model_config = ConfigDict(frozen=True, extra="forbid")
