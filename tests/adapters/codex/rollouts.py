"""Build small Codex rollouts for tests, in the record shapes of docs/formats/codex.md and Codex's own
`ResponseItem` types (function_call, custom_tool_call, local_shell_call and their outputs)."""

import json
from pathlib import Path
from typing import Any

SESSION = "01a26ff6-f651-7cc3-86a1-ca0d67380158"


class Rollout:
    def __init__(self, root: Path, native_id: str = SESSION, *, folder: str = "sessions/2026/12/13", **meta: Any):
        self.path = root / folder / f"rollout-2026-12-13T16-13-05-{native_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("", encoding="utf-8")
        self.ordinal = 0
        self.add(
            "session_meta",
            {
                "id": native_id,
                "timestamp": "2026-12-13T15:13:05.000Z",
                "cwd": "/work/app",
                "originator": "codex-tui",
                "source": "cli",
                "thread_source": "user",
                "cli_version": "0.177.4",
                "creator_account_id": "acc-1",
                **meta,
            },
        )

    def add(self, kind: str, payload: dict[str, Any], **envelope: Any) -> "Rollout":
        line = {
            "ordinal": self.ordinal,
            "timestamp": f"2026-12-13T15:{13 + self.ordinal // 60:02d}:{self.ordinal % 60:02d}.000Z",
            "type": kind,
            "payload": payload,
            **envelope,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line) + "\n")
        self.ordinal += 1
        return self

    def item(self, kind: str, **fields: Any) -> "Rollout":
        return self.add("response_item", {"type": kind, **fields})

    def event(self, kind: str, **fields: Any) -> "Rollout":
        return self.add("event_msg", {"type": kind, **fields})

    def user(self, text: str, **envelope: Any) -> "Rollout":
        payload = {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}
        return self.add("response_item", payload, **envelope)

    def injected(self, role: str, text: str) -> "Rollout":
        return self.item("message", role=role, content=[{"type": "input_text", "text": text}])

    def reply(self, text: str, **fields: Any) -> "Rollout":
        return self.item("message", role="assistant", content=[{"type": "output_text", "text": text}], **fields)

    def call(self, call_id: str, name: str = "exec_command", **arguments: Any) -> "Rollout":
        return self.item("function_call", call_id=call_id, name=name, arguments=json.dumps(arguments))

    def output(self, call_id: str, output: Any = "ok") -> "Rollout":
        return self.item("function_call_output", call_id=call_id, output=output)
