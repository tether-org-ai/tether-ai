"""Fill the index from the adapters (SDD 7.2).

For each profile: list its sessions, compare fingerprints with the index, read only the new and changed ones, newest
first, and write what was read every half second. Nothing holds the database while a file is read, so the screens fill
as the scan goes and other connections can write. Skills and MCP servers are small, so they are re-read every time.
A failure in one adapter, profile or session is reported and skipped; it never stops the scan.

A profile of kind `desktop-account` is a view over another profile's transcript store (Claude Desktop pointers,
ADR-10). Its sessions are already indexed through that store, with `listed_in` naming the account, so only its
skills and MCP servers are scanned.
"""

import sqlite3
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime

from tether.adapters.base import ListedReader
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import Profile, session_key
from tether.domain.session import SessionMeta
from tether.index.db import says_damaged
from tether.index.diff import plan
from tether.index.repo import Repo, iso
from tether.index.text import DEFAULT_TOOL_OUTPUT_MAX_CHARS, Extracted, extract

UNREAD = "unread:"
"""Fingerprint prefix for a session that was listed but could not be read: it stays listed and is retried."""
LATER = "later:"
"""Fingerprint prefix for a session whose list entry is up to date and whose text is still to be read again."""
SLOW_READ_S = 0.5
REST = 10
"""An agent writes to its session every few seconds. When reading it takes longer than `SLOW_READ_S`, it is read again
only after `REST` times as long as the last read took, so a long session costs a tenth of the time and not all of it."""
STORE_EVERY_S = 0.5
STORE_EVERY_CHARS = 8_000_000
"""Sessions that were read are stored together: after this long, or when they hold this much text."""


@dataclass
class Failure:
    where: str
    error: str
    """The error's type and message. Never any session content."""


@dataclass
class ScanReport:
    profiles: int = 0
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    removed: int = 0
    skills: int = 0
    mcp_entries: int = 0
    seconds: float = 0.0
    failures: list[Failure] = field(default_factory=list)

    @property
    def read(self) -> int:
        return self.new + self.changed


@dataclass
class _Read:
    """A session that was read and is still to be stored."""

    meta: SessionMeta
    text: Extracted | None
    """None when it could not be read."""

    @property
    def chars(self) -> int:
        return sum(len(row[3]) for row in self.text.rows) if self.text else 0


def _describe(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"


class Scanner:
    def __init__(
        self,
        conn: sqlite3.Connection,
        registry: Registry,
        *,
        tool_output_max_chars: int = DEFAULT_TOOL_OUTPUT_MAX_CHARS,
        shared: Mapping[str, tuple[str, str]] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        on_progress: Callable[[ScanReport], None] | None = None,
    ) -> None:
        self.conn = conn
        self.repo = Repo(conn)
        self.registry = registry
        self.tool_output_max_chars = tool_output_max_chars
        self.clock = clock
        self.shared: Mapping[str, tuple[str, str]] = shared if shared is not None else {}
        """Session key -> (who shared it, when) for sessions that were imported from a package."""
        self.on_progress = on_progress
        """Called after each session that was read, with the report so far."""
        self.timer: Callable[[], float] = time.monotonic
        self._reads: dict[str, tuple[float, float]] = {}
        """Session key -> when this scanner last read it, and how long that took."""
        self._put_off: dict[str, str] = {}
        """Session key -> profile, for the sessions whose text is still to be read again."""

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self.conn.execute("BEGIN IMMEDIATE")  # waits for another writer here, where waiting works
        try:
            yield
        except BaseException:
            if self.conn.in_transaction:  # SQLite ends it by itself after some errors, such as a damaged file
                self.conn.execute("ROLLBACK")
            raise
        self.conn.execute("COMMIT")

    def _resting(self, key: str) -> bool:
        ended, took = self._reads.get(key, (0.0, 0.0))
        return took >= SLOW_READ_S and self.timer() - ended < REST * took

    def due(self) -> set[str]:
        """The profiles with a session whose text was put off and can be read now."""
        return {profile_id for key, profile_id in self._put_off.items() if not self._resting(key)}

    def scan_all(self) -> ScanReport:
        started = time.perf_counter()
        report = ScanReport()
        for loaded in self.registry.adapters.values():
            self._scan_adapter(loaded, report)
        self.repo.set_meta("last_full_scan", iso(self.clock()))
        report.seconds = time.perf_counter() - started
        return report

    def _scan_adapter(self, loaded: LoadedAdapter, report: ScanReport) -> None:
        adapter = loaded.adapter
        try:
            profiles = adapter.detect()
        except Exception as exc:
            report.failures.append(Failure(f"{loaded.id}: detect", _describe(exc)))
            return  # keep what the index has: a failed detection is not proof that the profiles are gone
        for gone in self.repo.profile_ids(loaded.id) - {p.id for p in profiles}:
            self.repo.delete_profile(gone)
        try:
            version = adapter.installed_version()
        except Exception:
            version = None
        for profile in profiles:
            self.scan_profile(loaded, profile, report, version=version)

    def scan_profile(
        self,
        loaded: LoadedAdapter,
        profile: Profile,
        report: ScanReport | None = None,
        *,
        version: str | None = None,
    ) -> ScanReport:
        """Scan one profile: its row, its sessions (unless it is a view over another store), skills and MCP."""
        report = report if report is not None else ScanReport()
        started = time.perf_counter()
        self.repo.upsert_profile(
            profile,
            agent_version=version,
            writable="sessions.write" in loaded.capabilities,  # what the account is shown by
            now=self.clock(),
        )
        report.profiles += 1
        if profile.kind != "desktop-account":
            self._scan_sessions(loaded, profile, report)
        self._scan_extensions(loaded, profile, report)
        report.seconds += time.perf_counter() - started
        return report

    def rescan(self, profile_ids: set[str]) -> ScanReport:
        """Scan only the named profiles, as the watcher does after files change."""
        report = ScanReport()
        for loaded in self.registry.adapters.values():
            try:
                profiles = [p for p in loaded.adapter.detect() if p.id in profile_ids]
            except Exception as exc:
                report.failures.append(Failure(f"{loaded.id}: detect", _describe(exc)))
                continue
            try:
                version = loaded.adapter.installed_version()
            except Exception:
                version = None
            for profile in profiles:
                self.scan_profile(loaded, profile, report, version=version)
        # What could be read has been. One whose profile or listing failed is read by the next scan that finds it.
        for key in [k for k, owner in self._put_off.items() if owner in profile_ids and not self._resting(k)]:
            del self._put_off[key]
        return report

    def _scan_sessions(self, loaded: LoadedAdapter, profile: Profile, report: ScanReport) -> None:
        adapter = loaded.adapter
        try:
            listed = list(adapter.list_sessions(profile))
        except Exception as exc:
            report.failures.append(Failure(profile.id, f"listing sessions failed: {_describe(exc)}"))
            return
        stored = self.repo.session_fingerprints(profile.id)
        waiting = {key for key, value in stored.items() if value.startswith(LATER)}
        work = plan(listed, {key: value.removeprefix(LATER) for key, value in stored.items()})
        if work.gone:
            with self._transaction():
                self.repo.delete_sessions(work.gone)
            for key in work.gone:
                self._put_off.pop(key, None)
            report.removed += len(work.gone)
        self._update_listed(profile, work.unchanged, report)
        report.unchanged += len(work.unchanged)
        now_due = [m for m in work.unchanged if m.key in waiting and not self._resting(m.key)]
        report.unchanged -= len(now_due)
        new = {m.key for m in work.new}
        waiting_to_store: list[_Read] = []
        chars, stored_at = 0, self.timer()
        for meta in sorted([*work.to_read, *now_due], key=lambda m: m.updated_at, reverse=True):
            if meta.key not in new and self._resting(meta.key):
                with self._transaction():
                    self.repo.update_listing(
                        meta.model_copy(update={"fingerprint": LATER + meta.fingerprint}), now=self.clock()
                    )
                self._put_off[meta.key] = profile.id
            elif self.repo.stored_fingerprint(meta.key) == meta.fingerprint:
                report.unchanged += 1  # another scan has read it since this one began
                continue
            else:
                read = self._read_session(loaded, profile, meta, report)
                waiting_to_store.append(read)
                chars += read.chars
                if chars >= STORE_EVERY_CHARS or self.timer() - stored_at >= STORE_EVERY_S:
                    self._store(waiting_to_store)
                    waiting_to_store, chars, stored_at = [], 0, self.timer()
            if meta.key in new:
                report.new += 1
            else:
                report.changed += 1
            if self.on_progress is not None:
                self.on_progress(report)
        self._store(waiting_to_store)

    def _update_listed(self, profile: Profile, unchanged: list[SessionMeta], report: ScanReport) -> None:
        """The archived flag and the profiles that share the history can change without a session's own files: Claude
        Desktop keeps the flag in an index file too, written apart from the session's pointer, and a link to a shared
        folder changes no transcript. The list shows both, so either counts as a change."""
        archived = self.repo.archived_keys(profile.id)
        history = self.repo.history_of(profile.id)
        flipped = [
            meta
            for meta in unchanged
            if meta.archived != (meta.key in archived)
            or meta.history_profiles != history.get(meta.key, meta.history_profiles)
        ]
        if flipped:
            with self._transaction():
                for meta in flipped:
                    self.repo.set_archived(meta.key, meta.archived)
                    self.repo.set_history(meta.key, meta.history_profiles)
        report.unchanged -= len(flipped)
        report.changed += len(flipped)

    def _read_session(self, loaded: LoadedAdapter, profile: Profile, meta: SessionMeta, report: ScanReport) -> _Read:
        began = self.timer()
        self._put_off.pop(meta.key, None)
        try:
            adapter = loaded.adapter
            if isinstance(adapter, ListedReader):
                session = adapter.read_listed(profile, meta)
            else:
                session = adapter.read_session(meta.ref)
            text = extract(session, self.tool_output_max_chars)
        except Exception as exc:
            report.failures.append(Failure(meta.key, f"reading the session failed: {_describe(exc)}"))
            return _Read(meta, None)
        ended = self.timer()
        self._reads[meta.key] = (ended, ended - began)
        return _Read(meta, text)

    def _store(self, sessions: list[_Read]) -> None:
        if not sessions:
            return
        with self._transaction():
            for read in sessions:
                self._store_session(read.meta, read.text)

    def _store_session(self, meta: SessionMeta, text: Extracted | None) -> None:
        if text is None:
            self.repo.upsert_session(
                meta.model_copy(update={"fingerprint": UNREAD + meta.fingerprint}), now=self.clock()
            )
            self.repo.replace_messages(meta.key, [])
            return
        self.repo.upsert_session(meta, est_tokens=text.est_tokens, preview=text.preview, now=self.clock())
        for profile_id in (meta.ref.profile_id, *meta.history_profiles):
            was = session_key(meta.ref.agent, profile_id, meta.ref.native_id)
            if was in self.shared:  # where it was imported to, before its history was shared
                self.repo.set_shared(meta.key, *self.shared[was])
        self.repo.replace_messages(meta.key, text.rows)

    def _scan_extensions(self, loaded: LoadedAdapter, profile: Profile, report: ScanReport) -> None:
        adapter = loaded.adapter
        try:
            skills = adapter.list_skills(profile) if "skills.read" in loaded.capabilities else []
            self.repo.replace_skills(profile.id, skills, now=self.clock())
            report.skills += len(skills)
        except Exception as exc:
            if says_damaged(exc):
                raise  # the index, not a skill: nothing more can be stored
            report.failures.append(Failure(profile.id, f"reading skills failed: {_describe(exc)}"))
        try:
            entries = adapter.read_mcp(profile) if "mcp.read" in loaded.capabilities else []
            self.repo.replace_mcp(profile.id, entries, now=self.clock())
            report.mcp_entries += len(entries)
        except Exception as exc:
            if says_damaged(exc):
                raise
            report.failures.append(Failure(profile.id, f"reading MCP servers failed: {_describe(exc)}"))
