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


def test_the_readme_says_which_release_reads_each_agent() -> None:
    table = (ROOT / "README.md").read_text().split("## Supported agents")[1].split("\n## ")[0]
    rows = [[cell.strip() for cell in line.split("|")[1:-1]] for line in table.splitlines() if line.startswith("|")]
    header, agents = rows[0], rows[2:]
    name, read, change = header.index("Agent"), header.index("Read"), header.index("Change sessions")
    assert len(agents) == 9
    for row in agents:
        released = {"**Claude**": ("v0.1", "v0.2"), "**Codex**": ("0.1.2", "v0.2"), "**OpenCode**": ("v0.3", "v0.3")}
        released |= {"**Cursor**": ("v0.3", "Later"), "**Cursor CLI**": ("v0.3", "v0.3")}
        released |= dict.fromkeys(("**Antigravity**", "**Antigravity CLI**"), ("v0.3", "v0.3: delete, rename"))
        expected = released.get(row[name], ("Planned", "Later"))
        assert (row[read], row[change]) == expected, row[name]


def test_the_readme_links_work_on_pypi() -> None:
    """The README is the PyPI project page, where a relative link or image points nowhere."""
    text = (ROOT / "README.md").read_text()
    targets = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset|href)="([^"]+)"', text)
    assert targets
    assert [t for t in targets if not t.startswith(("https://", "#"))] == []
