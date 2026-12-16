"""The user docs show only commands that exist (Tier 8, task 8.2.2)."""

import re
import shlex
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether.cli import app

ROOT = Path(__file__).resolve().parent.parent
USER_DOCS = ("docs/quick-start.md", "docs/faq.md", "docs/adapter-guide.md")
FENCE = re.compile(r"^```(?:bash|sh|shell)\n(.*?)^```", re.MULTILINE | re.DOTALL)
PREFIXES = ("tether ", "uvx tether-hub")


def commands(doc: str) -> list[list[str]]:
    """The `tether` arguments of every shell line in the doc's bash blocks that runs `tether` or `uvx tether-hub`."""
    found: list[list[str]] = []
    for block in FENCE.findall((ROOT / doc).read_text()):
        for raw in block.replace("\\\n", " ").splitlines():
            line = raw.strip()
            if not line.startswith(PREFIXES):
                continue
            words = shlex.split(line, comments=True)
            found.append(words[2:] if words[0] == "uvx" else words[1:])
    return found


@pytest.mark.parametrize("doc", USER_DOCS)
def test_every_tether_command_in_the_user_docs_exists(doc: str) -> None:
    found = commands(doc)
    if doc != "docs/adapter-guide.md":
        assert found, f"{doc} shows no tether command"
    runner = CliRunner()
    for args in found:
        result = runner.invoke(app, [*args, "--help"])
        assert result.exit_code == 0, f"{doc}: `tether {' '.join(args)}` does not exist:\n{result.output}"
