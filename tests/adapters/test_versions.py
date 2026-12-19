import sys

from tether.adapters.versions import run_version_command


def test_version_command_runs_with_a_timeout_and_is_cached() -> None:
    run_version_command.cache_clear()
    assert run_version_command((sys.executable, "--version")) is not None
    assert run_version_command(("definitely-not-a-command-xyz", "--version")) is None
    assert run_version_command((sys.executable, "-c", "import time; time.sleep(5)"), 0.2) is None
