"""`tether doctor`, `tether init` and `tether index rebuild` (SDD 12.1).

`doctor` only looks: it creates nothing, not even the data folder, so it is safe to run first on any machine.
"""

import json
import os
import platform
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Annotated, Any

import typer

from tether import __version__
from tether.adapters import registry as adapter_registry
from tether.adapters.registry import Registry
from tether.adapters.versions import Gate, apply_gates
from tether.cli.output import EXIT_BLOCKED, JsonOption, fail, print_json, print_table, warn
from tether.cli.world import open_services, refresh_index
from tether.domain.identity import AGENT_NAMES, Profile
from tether.index import db as index_db
from tether.infra import config_file
from tether.infra.datadir import DataDir
from tether.infra.settings import Settings, load_settings

index_app = typer.Typer(help="Look after the search index.", no_args_is_help=True)
PROBE_TIMEOUT_S = 0.5


def server_url(settings: Settings) -> str:
    host = "127.0.0.1" if settings.server.host in ("0.0.0.0", "::", "") else settings.server.host  # noqa: S104 - display only
    shown = f"[{host}]" if ":" in host else host
    return f"http://{shown}:{settings.server.port}"


def server_running(settings: Settings) -> bool:
    """Whether a Tether.ai server answers on the configured address. Anything else on that port is not one."""
    try:
        with urllib.request.urlopen(f"{server_url(settings)}/api/health", timeout=PROBE_TIMEOUT_S) as response:  # noqa: S310 - http only
            body = json.loads(response.read(2000))
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return isinstance(body, dict) and body.get("status") == "ok" and "version" in body


def agents_home_line(settings: Settings) -> str:
    """Where the agents' folders are read, and which setting chose it."""
    if settings.dev_home:
        return f"{settings.agents_home} (TETHER_DEV_HOME)"
    if settings.home_map:
        return f"{settings.agents_home} (TETHER_HOME_MAP: the host's {settings.home_map.host})"
    return str(settings.agents_home)


def load_registry(settings: Settings) -> Registry:
    disabled = [name for name, entry in settings.adapters.items() if not entry.enabled]
    home = settings.agents_home if settings.agents_home_set else None
    return adapter_registry.load(disabled=disabled, home=home, extra=settings.extra_profiles())


def detect_profiles(registry: Registry, settings: Settings) -> list[Profile]:
    found: list[Profile] = []
    for loaded in registry.adapters.values():
        try:
            for profile in loaded.adapter.detect():
                found.append(profile.model_copy(update={"label": settings.labels.get(profile.id) or profile.label}))
        except Exception as exc:
            warn(f"Warning: {loaded.id} could not look for profiles: {type(exc).__name__}: {exc}")
    return found


def index_facts(path: Path) -> dict[str, Any]:
    """What an existing index holds, read without creating or changing anything."""
    if not path.is_file():
        return {"present": False, "sessions": 0, "profiles": 0, "last_full_scan": None}
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            sessions = conn.execute("SELECT count(*) FROM sessions").fetchone()[0]
            profiles = conn.execute("SELECT count(*) FROM profiles").fetchone()[0]
            row = conn.execute("SELECT value FROM meta WHERE key = 'last_full_scan'").fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return {"present": True, "sessions": None, "profiles": None, "last_full_scan": None, "unreadable": True}
    return {"present": True, "sessions": sessions, "profiles": profiles, "last_full_scan": row[0] if row else None}


def adapter_rows(registry: Registry, gates: dict[str, Gate]) -> list[dict[str, Any]]:
    rows = []
    for adapter_id, loaded in registry.adapters.items():
        gate = gates.get(adapter_id)
        rows.append(
            {
                "id": adapter_id,
                "name": AGENT_NAMES.get(adapter_id, adapter_id),
                "version": gate.installed if gate else None,
                "version_status": gate.status if gate else "unknown",
                "tested_versions": list(loaded.adapter.tested_versions),
                "capabilities": sorted(loaded.capabilities),
                "warnings": [*loaded.warnings],
            }
        )
    return rows


@index_app.callback()
def index_callback() -> None:
    """Look after the search index."""


def doctor(as_json: JsonOption = False) -> None:
    """Show versions, settings, the data folder and what Tether.ai can see on this machine."""
    settings = load_settings()
    data = DataDir(settings.home)
    registry = load_registry(settings)
    gates = apply_gates(registry)
    profiles = detect_profiles(registry, settings)
    index = index_facts(data.index_db)
    running = server_running(settings)
    problems = list(data.problems())
    unverified = [
        f"{AGENT_NAMES.get(a, a)}: {gate.message}"
        for a, gate in gates.items()
        if gate.status != "tested" and gate.message
    ]
    problems += [f"Adapter {name} is off: {why}" for name, why in sorted(registry.failures.items())]
    overrides = sorted(name for name in os.environ if name.startswith("TETHER_"))
    if as_json:
        print_json(
            {
                "version": __version__,
                "python": platform.python_version(),
                "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
                "data_folder": str(data.root),
                "config_file": str(data.config_file),
                "environment": overrides,
                "server": {"url": f"{server_url(settings)}/", "running": running},
                "watcher": "running" if running else "stopped",
                "agents_home": str(settings.agents_home),
                "adapters": adapter_rows(registry, gates),
                "profiles": [
                    {
                        "id": p.id,
                        "agent": p.agent,
                        "kind": p.kind,
                        "root": str(p.root),
                        "label": p.label,
                        "email": p.account.email if p.account else None,
                    }
                    for p in profiles
                ],
                "index": index,
                "unverified_formats": unverified,
                "problems": problems,
            }
        )
        return
    rows = [
        ("Tether.ai", __version__),
        ("Python", f"{platform.python_version()} ({sys.executable})"),
        ("Platform", f"{platform.system()} {platform.release()} {platform.machine()}"),
        ("Data folder", f"{data.root}" + ("" if data.root.exists() else " (created on first start)")),
        ("Config file", f"{data.config_file}" + ("" if data.config_file.is_file() else " (not present: defaults)")),
        ("Environment", ", ".join(overrides) if overrides else "no TETHER_* variables set"),
        ("Server", f"{server_url(settings)}/" + (" (running)" if running else " (not running)")),
        ("Watcher", "running (inside the server)" if running else "stopped: it runs while `tether serve` does"),
        ("Agents home", agents_home_line(settings)),
        (
            "Index",
            "not built yet"
            if not index["present"]
            else f"{index['sessions']} sessions, {index['profiles']} profiles, "
            f"last full scan {index['last_full_scan']}",
        ),
    ]
    width = max(len(name) for name, _ in rows)
    for name, value in rows:
        typer.echo(f"{name:<{width}}  {value}")
    typer.echo("")
    print_table(
        "Agents",
        ["Agent", "Installed", "Status", "Tested versions", "Can"],
        [
            (
                a["name"],
                a["version"] or "not found",
                a["version_status"],
                ", ".join(a["tested_versions"]),
                ", ".join(a["capabilities"]),
            )
            for a in adapter_rows(registry, gates)
        ],
    )
    print_table(
        "Profiles",
        ["Id", "Kind", "Label", "Account", "Folder"],
        [(p.id, p.kind, p.label, p.account.email if p.account else None, p.root) for p in profiles],
    )
    for note in unverified:
        typer.secho(f"Unverified format: {note}", fg=typer.colors.YELLOW)
    for problem in problems:
        typer.secho(f"Warning: {problem}", fg=typer.colors.YELLOW)


def init(
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Do not ask for labels; keep what is there.")] = False,
    as_json: JsonOption = False,
) -> None:
    """Find agents and profiles, show them, and offer to name each profile (saved in config.toml)."""
    settings = load_settings()
    data = DataDir(settings.home).ensure()
    registry = load_registry(settings)
    profiles = detect_profiles(registry, settings)
    interactive = (
        not yes and not as_json and sys.stdin.isatty()
        if "PYTEST_CURRENT_TEST" not in os.environ
        else not yes and not as_json
    )
    labelled: dict[str, str] = {}
    if not as_json:
        print_table(
            "What Tether.ai found",
            ["Id", "Agent", "Kind", "Account", "Label"],
            [
                (p.id, AGENT_NAMES.get(p.agent, p.agent), p.kind, p.account.email if p.account else None, p.label)
                for p in profiles
            ],
        )
        if not profiles:
            warn("No agent profiles were found. Run an agent once, or point TETHER_DEV_HOME at its folder.")
    if interactive:
        for profile in profiles:
            answer = typer.prompt(
                f"Label for {profile.id} (Enter to keep, '-' to clear)",
                default=profile.label or "",
                show_default=bool(profile.label),
            ).strip()
            if answer == "-":
                config_file.set_label(data.config_file, profile.id, None)
            elif answer and answer != (profile.label or ""):
                config_file.set_label(data.config_file, profile.id, answer[:80])
                labelled[profile.id] = answer[:80]
    if as_json:
        print_json(
            {
                "data_folder": str(data.root),
                "profiles": [{"id": p.id, "agent": p.agent, "label": p.label} for p in profiles],
            }
        )
    else:
        typer.echo(f"Data folder: {data.root}")
        if labelled:
            typer.echo(f"Saved {len(labelled)} label(s) in {data.config_file}")
        typer.echo("Run `tether` to start, or `tether list` to see your sessions.")


@index_app.command("rebuild")
def rebuild(as_json: JsonOption = False) -> None:
    """Delete the search index and build it again from the agents' files."""
    settings = load_settings()
    if server_running(settings):
        fail(
            f"Tether.ai is running at {server_url(settings)}/ and holds the index open. Stop it, then rebuild.",
            EXIT_BLOCKED,
        )
    data = DataDir(settings.home).ensure()
    for candidate in (data.index_db, Path(f"{data.index_db}-wal"), Path(f"{data.index_db}-shm")):
        candidate.unlink(missing_ok=True)
    services = open_services()
    index_db.open_index(services.data.index_db).close()
    report = refresh_index(services)
    summary = {
        "profiles": report.profiles,
        "sessions": report.new + report.changed,
        "skills": report.skills,
        "mcp_servers": report.mcp_entries,
        "failures": len(report.failures),
        "seconds": round(report.seconds, 2),
    }
    if as_json:
        print_json(summary)
    else:
        typer.echo(
            f"Rebuilt the index: {summary['sessions']} sessions from {summary['profiles']} profiles in "
            f"{summary['seconds']} s ({summary['failures']} problems)."
        )
