"""What a tool call did, whichever agent made it: the shell command it ran and the files it wrote.

Agents name the same tool differently (`Bash`, `run_shell_command`, `exec`), so this looks at a name without its case
and separators, and at the few argument names they use. A call it does not know gives nothing: nothing is guessed."""

import json
import re
from typing import Any

from tether.domain.uir import ToolCallBlock

_CMD = re.compile(r'\bcmd\s*:\s*("(?:[^"\\]|\\.)*")')
_PATCHED = re.compile(r"\*\*\* (?:Add|Update|Delete) File: (.+?)(?=\\n|\n|$)")

_SHELLS = frozenset(
    {
        "bash",
        "exec",
        "execcommand",
        "localshell",
        "runcommand",
        "runshellcommand",
        "runterminalcmd",
        "runterminalcommand",
        "shell",
        "shellcommand",
    }
)
_COMMAND_KEYS = ("command", "cmd", "CommandLine")
_WRITERS = frozenset(
    {
        "createfile",
        "edit",
        "editfile",
        "multiedit",
        "multireplacefilecontent",
        "notebookedit",
        "replace",
        "replacefilecontent",
        "searchreplace",
        "strreplace",
        "write",
        "writefile",
        "writetofile",
    }
)
_PATH_KEYS = ("file_path", "filePath", "path", "notebook_path", "target_file", "TargetFile", "Path")


def _plain(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def exec_command(call: ToolCallBlock) -> dict[str, Any] | None:
    """The shell command inside a Codex `exec` call, when its JavaScript is the plain `tools.exec_command({cmd: ...})`
    shape (docs/formats/codex.md). Anything else is not guessed at."""
    script = call.input.get("input")
    if call.name != "exec" or not isinstance(script, str):
        return None
    found = _CMD.search(script)
    if found is None:
        return None
    try:
        command = json.loads(found.group(1))
    except ValueError:
        return None
    if not isinstance(command, str):
        return None
    return {"command": command, "description": "Run a shell command"}


def shell_command(call: ToolCallBlock) -> str | None:
    """The command a call ran in a shell, or None when it ran none."""
    inside = exec_command(call)
    if inside is not None:
        return str(inside["command"])
    if _plain(call.name) not in _SHELLS:
        return None
    for key in _COMMAND_KEYS:
        value = call.input.get(key)
        if isinstance(value, list) and value and all(isinstance(part, str) for part in value):
            # ["bash", "-lc", "make test"]: the last part is what was run
            wrapped = len(value) == 3 and value[1] in ("-c", "-lc")
            return str(value[2]) if wrapped else " ".join(value)
        if isinstance(value, str) and value.strip():
            return value
    return None


def written_files(call: ToolCallBlock) -> list[str]:
    """The files a call wrote, changed or deleted with a tool made for that. What a shell command wrote is not known."""
    if _plain(call.name) in _WRITERS:
        return [v for key in _PATH_KEYS if isinstance(v := call.input.get(key), str) and v][:1]
    if _plain(call.name) in ("applypatch", "patch", "exec"):
        text = "\n".join(v for v in call.input.values() if isinstance(v, str))
        return list(dict.fromkeys(path.strip() for path in _PATCHED.findall(text)))
    return []
