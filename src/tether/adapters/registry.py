"""Find, load and gate adapters (SDD 5.2).

Adapters are plug-ins in the `tether.adapters` entry-point group. One that fails to import or to construct is
disabled and reported; it never stops the app (NFR-MAINT-01).
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import Any

from tether.adapters.base import SESSION_CHANGES, AgentAdapter

ENTRY_POINT_GROUP = "tether.adapters"


@dataclass
class LoadedAdapter:
    id: str
    adapter: AgentAdapter
    capabilities: set[str]
    warnings: list[str] = field(default_factory=list)


@dataclass
class Registry:
    adapters: dict[str, LoadedAdapter] = field(default_factory=dict)
    failures: dict[str, str] = field(default_factory=dict)  # entry point name -> why it was disabled

    def get(self, adapter_id: str) -> LoadedAdapter | None:
        return self.adapters.get(adapter_id)

    def can(self, adapter_id: str, capability: str) -> bool:
        loaded = self.adapters.get(adapter_id)
        return loaded is not None and capability in loaded.capabilities

    def plans(self, adapter_id: str, change: str) -> bool:
        """Whether the agent's sessions can be written and its adapter has a `plan_<change>`. An adapter declares
        `sessions.write` only when its writes are finished (ADR-18), so the method alone does not count."""
        return self.can(adapter_id, "sessions.write") and callable(
            getattr(self.adapters[adapter_id].adapter, f"plan_{change}", None)
        )

    def session_changes(self, adapter_id: str) -> list[str]:
        """What a person can change in this agent's sessions: `delete`, `rename`, `edit` and `fork`, or none."""
        return [name for name in SESSION_CHANGES if self.plans(adapter_id, name)]

    def read_only_why(self, adapter_id: str) -> str | None:
        """What an agent says about the changes to its sessions that are not offered (`read_only_why`, optional)."""
        loaded = self.adapters.get(adapter_id)
        if loaded is None or len(self.session_changes(adapter_id)) == len(SESSION_CHANGES):
            return None
        why = getattr(loaded.adapter, "read_only_why", None)
        return why if isinstance(why, str) else None

    def takes_sessions(self, adapter_id: str) -> bool:
        """Whether a session of another agent, or a shared one, can be written into this agent."""
        return self.plans(adapter_id, "import")


def _factory(entry: EntryPoint) -> Callable[[], Any]:
    return entry.load()  # type: ignore[no-any-return]


def load(
    entries: Iterable[EntryPoint] | None = None,
    *,
    disabled: Iterable[str] = (),
    factory: Callable[[EntryPoint], Callable[..., Any]] = _factory,
    home: Path | None = None,
    extra: Mapping[str, list[Path]] | None = None,
) -> Registry:
    """Load every adapter entry point. `disabled` holds adapter ids switched off in the settings. `home` makes the
    adapters look for the agents' folders under that folder instead of the user's home (TETHER_DEV_HOME). `extra` holds
    more profile folders by entry point name (`[[profiles]]` in the settings)."""
    registry = Registry()
    off = set(disabled)
    for entry in entries if entries is not None else entry_points(group=ENTRY_POINT_GROUP):
        try:
            make = factory(entry)
            options: dict[str, Any] = {} if home is None else {"home": home}
            if extra and extra.get(entry.name):
                options["extra_profiles"] = extra[entry.name]
            instance = make(**options)
            if not isinstance(instance, AgentAdapter):
                raise TypeError(f"{entry.value} does not implement the adapter contract")
            adapter_id = instance.id
            if adapter_id in off or entry.name in off:
                continue
            if adapter_id in registry.adapters:
                raise ValueError(f"two adapters claim the id {adapter_id!r}")
            registry.adapters[adapter_id] = LoadedAdapter(
                id=adapter_id, adapter=instance, capabilities=set(instance.capabilities)
            )
        except Exception as exc:
            registry.failures[entry.name] = f"{type(exc).__name__}: {exc}"
    return registry
