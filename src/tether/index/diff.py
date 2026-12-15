"""Which sessions need re-reading (SDD 7.2 step 2): compare listed fingerprints with the stored ones."""

from collections.abc import Iterable
from dataclasses import dataclass, field

from tether.domain.session import SessionMeta


@dataclass
class ScanPlan:
    new: list[SessionMeta] = field(default_factory=list)
    changed: list[SessionMeta] = field(default_factory=list)
    unchanged: list[SessionMeta] = field(default_factory=list)
    gone: list[str] = field(default_factory=list)
    """Keys of sessions the index has and the agent no longer lists."""

    @property
    def to_read(self) -> list[SessionMeta]:
        return [*self.new, *self.changed]


def plan(listed: Iterable[SessionMeta], stored: dict[str, str]) -> ScanPlan:
    """`stored` maps session key to fingerprint. A session is new when its key is unknown, changed when its
    fingerprint differs, gone when the index has it and the listing does not. Equal fingerprints cost nothing."""
    result = ScanPlan()
    seen: set[str] = set()
    for meta in listed:
        seen.add(meta.key)
        known = stored.get(meta.key)
        if known is None:
            result.new.append(meta)
        elif known != meta.fingerprint:
            result.changed.append(meta)
        else:
            result.unchanged.append(meta)
    result.gone = sorted(key for key in stored if key not in seen)
    return result
