"""Read one session as UIR for the viewer and the export, keeping the last few in memory.

A long transcript takes a moment to parse, and the viewer asks for it page after page, so the parsed session is kept
per (key, fingerprint): when the scanner sees the file change, the fingerprint changes and the old copy is not used.
"""

import threading
from collections import OrderedDict

from tether.adapters.registry import Registry
from tether.domain.session import SessionMeta
from tether.domain.uir import UIRSession

KEEP = 4


class SessionUnreadable(Exception):
    """The session's agent is not loaded, or its files could not be read."""


class SessionReader:
    def __init__(self, registry: Registry, keep: int = KEEP) -> None:
        self._registry = registry
        self._keep = keep
        self._lock = threading.Lock()
        self._cache: OrderedDict[tuple[str, str], UIRSession] = OrderedDict()

    def read(self, meta: SessionMeta) -> UIRSession:
        stamp = (meta.key, meta.fingerprint)
        with self._lock:
            hit = self._cache.get(stamp)
            if hit is not None:
                self._cache.move_to_end(stamp)
                return hit
        loaded = self._registry.get(meta.ref.agent)
        if loaded is None:
            raise SessionUnreadable(f"the {meta.ref.agent} adapter is not loaded")
        try:
            session = loaded.adapter.read_session(meta.ref)
        except Exception as exc:
            raise SessionUnreadable(f"{type(exc).__name__}: {exc}") from exc
        with self._lock:
            self._cache[stamp] = session
            for stale in [k for k in self._cache if k[0] == meta.key and k != stamp]:
                del self._cache[stale]
            while len(self._cache) > self._keep:
                self._cache.popitem(last=False)
        return session
