"""The desktop app's newer store (docs/formats/cursor.md): each chat in a folder of its own, as the CLI keeps its
sessions. The app moves the chats of its database there and leaves the old copy, so a chat can be in both."""

from pathlib import Path

from tether.adapters.cursor import mirror
from tether.adapters.sdk import cursor_host
from tether.adapters.sdk.cursor_blobs import Conversation


def host_of(home: Path) -> Path:
    """The app looks for it in the home folder itself, whatever `GROK_HOME` says."""
    return home / ".grok" / "agent-host-daemon"


def read(folder: cursor_host.Folder) -> Conversation:
    """A chat's messages, from the text mirror when its own can't be read. Raises ValueError when there is neither."""
    why: ValueError | None = None
    found = Conversation()
    try:
        found = cursor_host.conversation(folder)
    except ValueError as error:
        why = error
    if found.messages:
        return found
    host = folder.path.parents[1]
    if (path := mirror.find(host / "projects", folder.native_id)) is not None:
        messages, note = mirror.read(path, folder.native_id)
        return Conversation(messages, [note])
    if why is not None:
        raise why
    return found
