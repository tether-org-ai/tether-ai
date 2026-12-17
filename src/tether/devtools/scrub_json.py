"""Scrub JSON and JSONL documents value by value. Keys and structure never change."""

import json
import re
from typing import Any

from tether.devtools.scrub_text import TextScrubber

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def scrub_key(key: str, scrubber: TextScrubber) -> str:
    """Object keys are structure, except when the object is a map keyed by data: project paths, ids, emails."""
    if key.startswith(("/", "~")) or scrubber.home in key or _UUID.match(key) or "@" in key:
        return scrubber.text(key, "")
    if scrubber.username.lower() in key.lower():
        return scrubber.text(key, "")
    return key


EMPTIED = frozenset({"base_instructions"})
"""Fields holding an agent's whole system prompt: long, and the part most likely to carry someone's own rules."""


def _scrub_record(record: Any, scrubber: TextScrubber) -> Any:
    """One JSONL record. A Codex `world_state` snapshot (AGENTS.md text, tool lists, skills) is emptied first."""
    if isinstance(record, dict) and record.get("type") == "world_state" and isinstance(record.get("payload"), dict):
        record = {**record, "payload": {**record["payload"], "state": {}}}
    return scrub_value(record, scrubber)


def scrub_value(value: Any, scrubber: TextScrubber, key: str = "") -> Any:
    """Scrub any JSON value. Strings that hold JSON themselves are parsed, scrubbed and re-encoded."""
    if isinstance(value, dict):
        return {
            scrub_key(str(k), scrubber): {} if k in EMPTIED else scrub_value(v, scrubber, str(k))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub_value(v, scrubber, key) for v in value]
    if isinstance(value, str):
        stripped = value.strip()
        if len(stripped) > 1 and stripped[0] in "[{" and stripped[-1] in "]}":
            try:
                inner = json.loads(stripped)
            except ValueError:
                pass
            else:
                return json.dumps(scrub_value(inner, scrubber, key), ensure_ascii=False, separators=(",", ":"))
        return scrubber.text(value, key)
    return value


def scrub_json_text(text: str, scrubber: TextScrubber) -> str:
    """A whole .json file. Pretty-printed files stay pretty-printed."""
    data = json.loads(text)
    pretty = "\n" in text.strip()
    out = scrub_value(data, scrubber)
    if pretty:
        return json.dumps(out, ensure_ascii=False, indent=2) + ("\n" if text.endswith("\n") else "")
    return json.dumps(out, ensure_ascii=False, separators=(",", ":")) + ("\n" if text.endswith("\n") else "")


def scrub_jsonl_text(text: str, scrubber: TextScrubber) -> str:
    """A JSONL file, line by line. A line that isn't JSON (a half-written last line) is scrubbed as prose."""
    lines = []
    for line in text.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        ending = line[len(body) :]
        if not body.strip():
            lines.append(line)
            continue
        try:
            record = json.loads(body)
        except ValueError:
            lines.append(scrubber.prose(body) + ending)
            continue
        lines.append(json.dumps(_scrub_record(record, scrubber), ensure_ascii=False, separators=(",", ":")) + ending)
    return "".join(lines)
