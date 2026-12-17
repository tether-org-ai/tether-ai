import json

from tether.devtools.scrub_json import scrub_json_text, scrub_jsonl_text, scrub_value
from tether.devtools.scrub_text import REDACTED, TextScrubber

HOME = "/home/alice"
SID = "0d04ac5e-7f04-4c5f-a934-56ec978ecfe4"


def test_keys_and_types_are_kept_values_scrubbed() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    record = {
        "type": "user",
        "sessionId": SID,
        "cwd": "/home/alice/code/secret-project",
        "message": {"role": "user", "content": [{"type": "text", "text": "Please fix my login bug"}]},
        "usage": {"input_tokens": 12},
        "isSidechain": False,
    }
    out = scrub_value(record, s)
    assert set(out) == set(record)
    assert out["type"] == "user"
    assert out["message"]["role"] == "user"
    assert out["message"]["content"][0]["type"] == "text"
    assert out["message"]["content"][0]["text"] != "Please fix my login bug"
    assert out["usage"] == {"input_tokens": 12}
    assert out["isSidechain"] is False
    assert "alice" not in json.dumps(out)
    assert "secret-project" not in json.dumps(out)


def test_ids_still_match_across_records() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    a = scrub_value({"uuid": SID}, s)
    b = scrub_value({"parentUuid": SID}, s)
    assert a["uuid"] == b["parentUuid"] != SID


def test_json_inside_strings_is_scrubbed() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    inner = json.dumps({"apiKey": "sk-live-0123456789abcdefghij", "note": "call me at home"})  # gitleaks:allow
    out = json.loads(scrub_value({"data": inner}, s)["data"])
    assert out["apiKey"] == REDACTED
    assert out["note"] != "call me at home"


def test_jsonl_keeps_one_record_per_line_and_tolerates_a_broken_last_line() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    text = '{"type":"user","text":"hello world"}\n{"type":"assistant","text":"hi there"}\n{"type":"assi'
    out = scrub_jsonl_text(text, s).split("\n")
    assert len(out) == 3
    assert json.loads(out[0])["type"] == "user"
    assert json.loads(out[1])["type"] == "assistant"
    assert len(out[2]) == len('{"type":"assi')


def test_pretty_json_files_stay_pretty() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    out = scrub_json_text('{\n  "title": "My private notes",\n  "count": 3\n}\n', s)
    assert out.startswith("{\n  ")
    assert out.endswith("\n")
    assert json.loads(out)["count"] == 3


def test_keys_that_are_data_are_scrubbed_but_structure_keys_are_kept() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    doc = {
        "projects": {"/home/alice/code/acme": {"trust": True}, SID: {"x": 1}, "alice@acme.dz": 1},
        "sessionId": "x",
    }
    out = scrub_value(doc, s)
    assert set(out) == {"projects", "sessionId"}
    keys = list(out["projects"])
    assert not any("alice" in k or "acme" in k or SID in k for k in keys)
    assert any(k.startswith("/home/user/") for k in keys)


def test_a_system_prompt_and_a_context_snapshot_are_emptied_not_scrambled() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt")
    meta = {"type": "session_meta", "payload": {"id": SID, "base_instructions": {"text": "You are a long prompt"}}}
    world = {"type": "world_state", "payload": {"full": True, "state": {"agents_md": "private rules", "tools": [1]}}}
    out = [
        json.loads(line)
        for line in scrub_jsonl_text(json.dumps(meta) + "\n" + json.dumps(world) + "\n", s).split("\n")
        if line
    ]
    assert out[0]["payload"]["base_instructions"] == {}
    assert out[1]["payload"] == {"full": True, "state": {}}
