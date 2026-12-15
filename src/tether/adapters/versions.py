"""Version gating (SDD 5.2, NFR-COMP-01): an agent newer than the adapter's tested versions is read-only."""

import re
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache

from tether.adapters.base import AgentAdapter
from tether.adapters.registry import Registry, strip_write_capabilities

_NUMBERS = re.compile(r"\d+")
_FIRST_VERSION = re.compile(r"\d+(?:\.\d+)+(?:[-+][0-9A-Za-z.]+)?")


def parse_version(text: str) -> tuple[int, ...] | None:
    """'2.1.339', 'codex-cli 0.177.4' or 'v1.5.30-beta' -> (2, 1, 339); None when there is no version."""
    match = _FIRST_VERSION.search(text)
    if not match:
        return None
    core = re.split(r"[-+]", match.group(0), maxsplit=1)[0]
    return tuple(int(n) for n in _NUMBERS.findall(core))


@dataclass(frozen=True)
class Gate:
    status: str  # "tested", "newer", "older", "unknown"
    installed: str | None
    newest_tested: str | None
    message: str | None = None


def check(installed: str | None, tested: list[str]) -> Gate:
    newest = max(tested, key=lambda v: parse_version(v) or (), default=None)
    if installed is None:
        return Gate("unknown", None, newest, "the installed version could not be determined")
    have = parse_version(installed)
    top = parse_version(newest) if newest else None
    if have is None or top is None:
        return Gate("unknown", installed, newest, f"version {installed!r} could not be read")
    if installed in tested or any(parse_version(v) == have for v in tested):
        return Gate("tested", installed, newest)
    if have > top:
        return Gate(
            "newer",
            installed,
            newest,
            f"version {installed} is newer than the newest tested version ({newest}); reading and searching work, "
            "changes are switched off",
        )
    return Gate("older", installed, newest, f"version {installed} is older than the tested versions ({newest})")


def apply_gates(registry: Registry, version_of: Callable[[AgentAdapter], str | None] | None = None) -> dict[str, Gate]:
    """Check every loaded adapter. A newer or unknown version removes its write capabilities (fail closed)."""
    lookup = version_of or (lambda adapter: adapter.installed_version())
    gates: dict[str, Gate] = {}
    for adapter_id, loaded in registry.adapters.items():
        try:
            installed = lookup(loaded.adapter)
        except Exception as exc:
            installed = None
            loaded.warnings.append(f"version check failed: {type(exc).__name__}")
        gate = check(installed, list(loaded.adapter.tested_versions))
        gates[adapter_id] = gate
        if gate.status in {"newer", "unknown"} and gate.message:
            strip_write_capabilities(loaded, gate.message)
    return gates


@cache
def run_version_command(command: tuple[str, ...], timeout: float = 3.0) -> str | None:
    """Run `<agent> --version` with a short timeout; cached for the life of the process."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (done.stdout or done.stderr).strip()
    return text.splitlines()[0] if text else None
