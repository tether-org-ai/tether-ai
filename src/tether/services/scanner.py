"""Fill the index from the adapters (SDD 7.2).

For each profile: list its sessions, compare fingerprints with the index, read only the new and changed ones, and
write them in batches of 500 inside one transaction. Skills and MCP servers are small, so they are re-read every time.
A failure in one adapter, profile or session is reported and skipped; it never stops the scan.

A profile of kind `desktop-account` is a view over another profile's transcript store (Claude Desktop pointers,
ADR-10). Its sessions are already indexed through that store, with `listed_in` naming the account, so only its
skills and MCP servers are scanned.
"""

import sqlite3
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime

from tether.adapters.base import WRITE_CAPABILITIES
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import Profile
from tether.domain.session import SessionMeta
from tether.index.diff import plan
from tether.index.repo import Repo, iso
from tether.index.text import DEFAULT_TOOL_OUTPUT_MAX_CHARS, extract

BATCH_SIZE = 500
UNREAD = "unread:"
"""Fingerprint prefix for a session that was listed but could not be read: it stays listed and is retried."""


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


def _describe(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"


class _Batch:
    """Group writes into transactions of at most `size` sessions."""

    def __init__(self, conn: sqlite3.Connection, size: int) -> None:
        self.conn, self.size, self.pending = conn, max(1, size), 0

    def __enter__(self) -> "_Batch":
        return self

    def tick(self) -> None:
        if self.pending == 0:
            self.conn.execute("BEGIN")
        self.pending += 1
        if self.pending >= self.size:
            self.flush()

    def flush(self) -> None:
        if self.pending:
            self.conn.execute("COMMIT")
            self.pending = 0

    def __exit__(self, *exc: object) -> None:
        if exc[0] is not None and self.pending:
            self.conn.execute("ROLLBACK")
            self.pending = 0
        else:
            self.flush()


class Scanner:
    def __init__(
        self,
        conn: sqlite3.Connection,
        registry: Registry,
        *,
        tool_output_max_chars: int = DEFAULT_TOOL_OUTPUT_MAX_CHARS,
        batch_size: int = BATCH_SIZE,
        shared: Mapping[str, tuple[str, str]] | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.conn = conn
        self.repo = Repo(conn)
        self.registry = registry
        self.tool_output_max_chars = tool_output_max_chars
        self.batch_size = batch_size
        self.clock = clock
        self.shared: Mapping[str, tuple[str, str]] = shared if shared is not None else {}
        """Session key -> (who shared it, when) for sessions that were imported from a package."""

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
            writable=bool(loaded.capabilities & WRITE_CAPABILITIES),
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
        return report

    def _scan_sessions(self, loaded: LoadedAdapter, profile: Profile, report: ScanReport) -> None:
        adapter = loaded.adapter
        try:
            listed = list(adapter.list_sessions(profile))
        except Exception as exc:
            report.failures.append(Failure(profile.id, f"listing sessions failed: {_describe(exc)}"))
            return
        work = plan(listed, self.repo.session_fingerprints(profile.id))
        report.unchanged += len(work.unchanged)
        with _Batch(self.conn, self.batch_size) as batch:
            for key in work.gone:
                batch.tick()
                self.repo.delete_sessions([key])
                report.removed += 1
            for meta, is_new in [(m, True) for m in work.new] + [(m, False) for m in work.changed]:
                batch.tick()
                self._index_session(loaded, meta, report)
                if is_new:
                    report.new += 1
                else:
                    report.changed += 1
            # Live flags change without a file changing: keep them current for sessions left alone.
            was_live = self.repo.live_keys(profile.id)
            for meta in work.unchanged:
                if meta.live != (meta.key in was_live):
                    batch.tick()
                    self.repo.set_live([meta.key], meta.live)
            # So can the archived flag: Claude Desktop keeps it in an index file too, written apart from the session's
            # own pointer. It decides whether the list shows the session, so it counts as a change.
            was_archived = self.repo.archived_keys(profile.id)
            for meta in work.unchanged:
                if meta.archived != (meta.key in was_archived):
                    batch.tick()
                    self.repo.set_archived(meta.key, meta.archived)
                    report.unchanged -= 1
                    report.changed += 1

    def _index_session(self, loaded: LoadedAdapter, meta: SessionMeta, report: ScanReport) -> None:
        try:
            session = loaded.adapter.read_session(meta.ref)
            extracted = extract(session, self.tool_output_max_chars)
        except Exception as exc:
            report.failures.append(Failure(meta.key, f"reading the session failed: {_describe(exc)}"))
            self.repo.upsert_session(
                meta.model_copy(update={"fingerprint": UNREAD + meta.fingerprint}), now=self.clock()
            )
            self.repo.replace_messages(meta.key, [])
            return
        self.repo.upsert_session(meta, est_tokens=extracted.est_tokens, preview=extracted.preview, now=self.clock())
        if meta.key in self.shared:
            self.repo.set_shared(meta.key, *self.shared[meta.key])
        self.repo.replace_messages(meta.key, extracted.rows)

    def _scan_extensions(self, loaded: LoadedAdapter, profile: Profile, report: ScanReport) -> None:
        adapter = loaded.adapter
        try:
            skills = adapter.list_skills(profile) if "skills.read" in loaded.capabilities else []
            self.repo.replace_skills(profile.id, skills, now=self.clock())
            report.skills += len(skills)
        except Exception as exc:
            report.failures.append(Failure(profile.id, f"reading skills failed: {_describe(exc)}"))
        try:
            entries = adapter.read_mcp(profile) if "mcp.read" in loaded.capabilities else []
            self.repo.replace_mcp(profile.id, entries, now=self.clock())
            report.mcp_entries += len(entries)
        except Exception as exc:
            report.failures.append(Failure(profile.id, f"reading MCP servers failed: {_describe(exc)}"))
