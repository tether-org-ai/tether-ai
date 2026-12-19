"""Ask an agent for its installed version. Tether.ai does not judge it: the people who run it decide which agent
versions to trust (ADR-15), so a newer or older agent is never reported as a problem."""

import subprocess
from functools import cache

from tether.adapters.base import AgentAdapter


@cache
def run_version_command(command: tuple[str, ...], timeout: float = 3.0) -> str | None:
    """Run `<agent> --version` with a short timeout; cached for the life of the process."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return None
    text = (done.stdout or done.stderr).strip()
    return text.splitlines()[0] if text else None


def installed(adapter: AgentAdapter) -> str | None:
    """The adapter's agent version for display; not being able to read it is not worth reporting."""
    try:
        return adapter.installed_version()
    except Exception:
        return None
