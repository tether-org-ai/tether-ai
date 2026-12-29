"""Rewrite a session's paths from one project folder to another (FR-SES-13, SDD 9.4).

The old folder is replaced wherever it is a whole path or the start of one (`/home/dana/api` and
`/home/dana/api/src/x.py`, but not `/home/dana/api2`), in string values only: never in the name of a field."""

import re
from collections.abc import Collection
from typing import Any

from tether.domain.uir import UIRSession
from tether.domain.uir_rules import active_path


class PathRewrite:
    """`old` replaced by `new` in anything made of JSON values."""

    def __init__(self, old: str, new: str) -> None:
        self.old, self.new = old, new
        self._pattern = re.compile(rf"(?<![\w.~-]){re.escape(old.rstrip('/'))}(?![\w.-])")
        self._new = new.rstrip("/") or "/"

    def __call__(self, value: Any) -> Any:
        if isinstance(value, str):
            return self._pattern.sub(lambda _: self._new, value)
        if isinstance(value, dict):
            if "signature" in value and value.get("type") == "thinking":
                return value  # Claude refuses thinking that is not what it signed
            return {k: self(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self(v) for v in value]
        return value

    def found_in(self, value: Any) -> int:
        """How many times the old folder is named in it."""
        if isinstance(value, str):
            return len(self._pattern.findall(value))
        if isinstance(value, dict):
            return sum(self.found_in(v) for v in value.values())
        return sum(self.found_in(v) for v in value) if isinstance(value, list) else 0

    def mentions(self, session: UIRSession, without: Collection[str] = ()) -> int:
        """How many paths of the conversation a rewrite changes, for the preview. The agent's own copies of the same
        words do not count, nor do the messages in `without`."""
        return sum(
            self.found_in(block.model_dump(mode="json"))
            for message in active_path(session)
            if message.id not in without
            for block in message.blocks
        )

    def session(self, session: UIRSession) -> UIRSession:
        """The session in the new folder: its folder field, its messages and the agent's own records."""
        document = self(session.model_dump(mode="json"))
        document["cwd"] = self.new
        return UIRSession.model_validate(document)

    def note(self, count: int) -> str:
        """What the preview says about it."""
        moved = f"The working folder changes from {self.old} to {self.new}."
        if count == 0:
            return f"{moved} No path in the conversation points into the old one."
        if count == 1:
            return f"{moved} 1 path in the conversation that points into the old one is rewritten."
        return f"{moved} {count:,} paths in the conversation that point into the old one are rewritten."
