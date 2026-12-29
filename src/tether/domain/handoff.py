"""A long session as one short brief for the agent that goes on with the work (FR-SES-12, SDD 9.3).

The rules only pick text that is in the session: what was asked first and last, the files and commands, the last error
and the last answer. Nothing is summarised, so nothing is made up, and no text leaves the computer."""

import re
from collections.abc import Callable
from dataclasses import dataclass

from tether.domain.identity import AGENT_NAMES
from tether.domain.markdown import fence
from tether.domain.tools import shell_command, written_files
from tether.domain.transfer import user_words
from tether.domain.uir import TextBlock, ToolCallBlock, ToolResultBlock, UIRSession
from tether.domain.uir_rules import active_path

BRIEF_LIMIT = 8000
"""The most characters a brief has: every session it starts pays for them again with each message."""

LAST_REQUESTS = 3
_CUT = " […]"
_NOT_A_REQUEST = re.compile(r"/[\w:.-]+$|\[Request interrupted by user")
"""A bare slash command (`/clear`) and the note an agent leaves when it was stopped: nobody asked for work with them."""


@dataclass(frozen=True)
class _Section:
    title: str
    floor: int
    """The characters it always gets when it needs them."""
    render: Callable[[int], str]
    """Its text in at most that many characters."""


def _cut(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(0, limit - len(_CUT))].rstrip() + _CUT


def _quoted(text: str) -> str:
    return "\n".join(f"> {line}".rstrip() for line in text.splitlines())


def _requests(texts: list[str], limit: int) -> str:
    """Each request as a quote. A long one gives way first, so that a short one next to it stays whole."""
    quotes = [_quoted(text) for text in texts]
    left = limit - 2 * (len(quotes) - 1)
    shares: dict[int, int] = {}
    for place, i in enumerate(sorted(range(len(quotes)), key=lambda i: len(quotes[i]))):
        shares[i] = min(len(quotes[i]), left // (len(quotes) - place))
        left -= shares[i]
    return "\n\n".join(_cut(quote, shares[i]) for i, quote in enumerate(quotes))


def _latest(lines: list[str], limit: int) -> list[str]:
    """The last lines that fit. When some do not, the first line says how many are missing."""
    if len("\n".join(lines)) <= limit:
        return lines
    kept: list[str] = []
    room = limit - 24
    for line in reversed(lines):
        if len(line) + 1 > room:
            break
        kept.insert(0, line)
        room -= len(line) + 1
    return [f"({len(lines) - len(kept)} earlier)", *kept]


def _one_line(command: str) -> str:
    first, *more = command.strip().splitlines()
    return _cut(first, 200) + (_CUT if more and len(first) <= 200 else "")


def _fenced(text: str, limit: int, shorten: Callable[[int], str]) -> str:
    whole = fence(text)
    return whole if len(whole) <= limit else fence(shorten(limit - 24))


def _end(text: str, limit: int) -> str:
    """The end of a long text, where an error says what went wrong."""
    return f"[…] {text[-limit:].lstrip()}"


def _output(block: ToolResultBlock) -> str:
    if isinstance(block.output, str):
        return block.output
    return "\n".join(b.text for b in block.output if isinstance(b, TextBlock))


@dataclass
class _Facts:
    asked: list[str]
    files: list[str]
    commands: list[str]
    error: str = ""
    failed: str | None = None
    """The command the last error came from."""
    said: str = ""


def _facts(session: UIRSession) -> _Facts:
    facts = _Facts(asked=[], files=[], commands=[])
    ran: dict[str, str] = {}
    folder = f"{session.cwd.rstrip('/')}/" if session.cwd else None
    for message in active_path(session):
        for block in message.blocks:
            if isinstance(block, TextBlock) and message.role == "user":
                words, _ = user_words(block.text)
                if words:
                    facts.asked.append(words)
            elif isinstance(block, TextBlock) and message.role == "assistant" and block.text.strip():
                facts.said = block.text.strip()
            elif isinstance(block, ToolCallBlock):
                command = shell_command(block)
                if command is not None and command.strip():
                    ran[block.call_id] = _one_line(command)
                    facts.commands.append(ran[block.call_id])
                for path in written_files(block):
                    shown = path.removeprefix(folder) if folder else path
                    if shown in facts.files:
                        facts.files.remove(shown)  # the file changed last is the last one listed
                    facts.files.append(shown)
            elif isinstance(block, ToolResultBlock) and block.is_error and _output(block).strip():
                facts.error, facts.failed = _output(block).strip(), ran.get(block.call_id)
    facts.asked = [text for text in facts.asked if not _NOT_A_REQUEST.match(text)] or facts.asked
    facts.commands = [c for i, c in enumerate(facts.commands) if i == 0 or c != facts.commands[i - 1]]
    return facts


def _sections(facts: _Facts) -> list[_Section]:
    """What the brief says, the most useful first: that is also the order in which spare room is given out."""
    found: list[_Section] = []
    if facts.asked:
        goal, last = facts.asked[0], facts.asked[1:][-LAST_REQUESTS:]
        found.append(_Section("Goal (the first request)", 1400, lambda n: _cut(_quoted(goal), n)))
        if last:
            found.append(_Section("Last requests, oldest first", 1500, lambda n: _requests(last, n)))
    if facts.said:
        found.append(_Section("Where it stopped (the assistant's last message)", 1800, lambda n: _cut(facts.said, n)))
    if facts.error:
        lead = f"From `{facts.failed}`:\n\n" if facts.failed and "`" not in facts.failed else ""

        def error(n: int) -> str:
            return lead + _fenced(facts.error, n - len(lead), lambda room: _end(facts.error, room))

        found.append(_Section("Last error", 700, error))
    if facts.files:
        files = [f"- {path}" for path in facts.files]
        found.append(_Section("Files changed, the latest last", 800, lambda n: "\n".join(_latest(files, n))))
    if facts.commands:
        ran = facts.commands
        found.append(
            _Section(
                "Commands run, the latest last",
                800,
                lambda n: _fenced("\n".join(ran), n, lambda k: "\n".join(_latest(ran, k))),
            )
        )
    return found


def brief(session: UIRSession, title: str | None = None) -> str:
    """The brief of a session, as Markdown of at most `BRIEF_LIMIT` characters."""
    agent = AGENT_NAMES.get(session.source.agent, session.source.agent)
    where = f", in `{_cut(session.cwd, 300)}`" if session.cwd else ""
    name = " ".join((title or session.title or "").split())
    lines = [
        f"# Handoff: {_cut(name, 120)}" if name else "# Handoff",
        "",
        f"Go on with work that was started in another {agent} session{where}. This is a short brief of that session, "
        "not all of it: look at the files as they are now before you change anything.",
    ]
    sections = _sections(_facts(session))
    room = BRIEF_LIMIT - len("\n".join(lines)) - sum(len(s.title) + 8 for s in sections)
    needs = [len(s.render(BRIEF_LIMIT)) for s in sections]
    given = [min(need, s.floor) for need, s in zip(needs, sections, strict=True)]
    spare = room - sum(given)
    for i, need in enumerate(needs):
        more = min(need - given[i], max(0, spare))
        given[i] += more
        spare -= more
    for section, limit in zip(sections, given, strict=True):
        lines += ["", f"## {section.title}", "", section.render(limit)]
    return _cut("\n".join(lines), BRIEF_LIMIT - 1) + "\n"
