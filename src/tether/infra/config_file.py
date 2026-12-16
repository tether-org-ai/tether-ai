"""Change `config.toml` without disturbing the rest of it (SDD 14.2).

The file is the user's: it may hold comments and settings this code knows nothing about. Edits go through tomlkit so
those survive, and the new file replaces the old one in a single rename, so a crash never leaves half a file.
"""

import os
import tempfile
import threading
from pathlib import Path

import tomlkit
from tomlkit.exceptions import TOMLKitError

_LOCK = threading.Lock()


class ConfigFileError(Exception):
    """The file exists but is not valid TOML, or cannot be written. Nothing was changed."""


def set_label(config_file: Path, profile_id: str, label: str | None) -> None:
    """Set (or, with None, remove) the label of a profile under `[labels]`."""
    with _LOCK:
        try:
            document = (
                tomlkit.parse(config_file.read_text(encoding="utf-8")) if config_file.exists() else tomlkit.document()
            )
        except (OSError, TOMLKitError) as exc:
            raise ConfigFileError(f"{config_file.name} could not be read: {exc}") from exc
        labels = document.get("labels")
        if label is None:
            if labels is not None and profile_id in labels:
                del labels[profile_id]
                if not labels:
                    del document["labels"]
            else:
                return
        else:
            if labels is None:
                labels = tomlkit.table()
                document["labels"] = labels
            labels[profile_id] = label
        _replace(config_file, tomlkit.dumps(document))


def _replace(path: Path, text: str) -> None:
    temp: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
        Path(temp).replace(path)
    except OSError as exc:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)
        raise ConfigFileError(f"{path.name} could not be written: {exc}") from exc
