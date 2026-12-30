"""The text mirror the app keeps of a chat (docs/formats/cursor.md): text only, but readable when the blobs are not."""

import json
from pathlib import Path

from tether.adapters.sdk.cursor_blobs import parts, typed_text
from tether.adapters.sdk.guard import check_readable
from tether.domain.uir import Block, RawRecord, TextBlock, UIRMessage

FORMAT = "cursor-mirror"


def find(home: Path, native: str) -> Path | None:
    """The mirror of one chat, whichever project it is filed under."""
    projects = home / ".cursor" / "projects"
    if not projects.is_dir() or Path(native).name != native:
        return None
    for project in sorted(projects.iterdir()):
        path = project / "agent-transcripts" / native / f"{native}.jsonl"
        if path.is_file():
            return path
    return None


def read(path: Path, native: str) -> tuple[list[UIRMessage], RawRecord]:
    """The messages of a mirror, and the note that this is all there was."""
    messages: list[UIRMessage] = []
    for number, line in enumerate(check_readable(path).read_text(encoding="utf-8", errors="replace").splitlines()):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("role") not in ("user", "assistant"):
            continue
        role, message = record["role"], record.get("message")
        texts = [
            p["text"] for p in parts(message if isinstance(message, dict) else {}) if isinstance(p.get("text"), str)
        ]
        said = [t for text in texts if (t := typed_text(text) if role == "user" else text)]
        if not said:
            continue
        blocks: list[Block] = [TextBlock(text=text) for text in said]
        if role == "assistant" and messages and messages[-1].role == "assistant":
            messages[-1] = messages[-1].model_copy(update={"blocks": [*messages[-1].blocks, *blocks]})
            continue
        parent = messages[-1].id if messages else None
        messages.append(UIRMessage(id=f"{native}:{number}", parent_id=parent, role=role, blocks=blocks))
    return messages, RawRecord(format=FORMAT, data={"path": str(path)})
