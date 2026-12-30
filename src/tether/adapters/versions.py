"""Ask an agent for its installed version. Tether.ai does not judge it: the people who run it decide which agent
versions to trust (ADR-15), so a newer or older agent is never reported as a problem."""

import os
import subprocess
import tempfile
from functools import cache

from tether.adapters.base import AgentAdapter

_OWN_FOLDERS = ("CODEX_HOME", "CLAUDE_CONFIG_DIR", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME",
                "XDG_CACHE_HOME", "OPENCODE_DB")  # fmt: skip
"""Variables that point an agent at its folders. Without them it uses the ones under HOME."""


@cache
def run_version_command(command: tuple[str, ...], timeout: float = 3.0) -> str | None:
    """Run `<agent> --version` with a short timeout; cached for the life of the process.

    The agent gets an empty home that is removed afterwards: some write a log or helper files each time they start, and
    reading an agent's version must not change its folders."""
    try:
        with tempfile.TemporaryDirectory(prefix="tether-version-", ignore_cleanup_errors=True) as home:
            env = {name: value for name, value in os.environ.items() if name not in _OWN_FOLDERS}
            env["HOME"] = env["USERPROFILE"] = home
            done = subprocess.run(  # noqa: S603 - fixed commands, no shell
                command, capture_output=True, text=True, timeout=timeout, check=False, env=env, cwd=home
            )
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
