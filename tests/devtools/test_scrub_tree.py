import json
import sqlite3
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tether.cli import app
from tether.devtools.scrub_text import TextScrubber
from tether.devtools.scrub_tree import find_leftovers, scrub_tree

HOME = "/home/alice"
PRIVATE = "Refactor the billing service for Acme"
runner = CliRunner()


def make_agent_folder(root: Path) -> Path:
    src = root / "agent"
    (src / "projects" / "-home-alice-code-acme").mkdir(parents=True)
    record = {"type": "user", "cwd": "/home/alice/code/acme", "message": {"role": "user", "content": PRIVATE}}
    (src / "projects" / "-home-alice-code-acme" / "0d04ac5e-7f04-4c5f-a934-56ec978ecfe4.jsonl").write_text(
        json.dumps(record) + "\n"
    )
    (src / "settings.json").write_text(json.dumps({"theme": "dark", "email": "alice@acme.dz"}))
    (src / "auth.json").write_text('{"token": "must-never-be-copied"}')
    (src / "notes.bin").write_bytes(b"\xff\xfe\x00\x01")
    db = sqlite3.connect(src / "opencode.db")
    db.execute("CREATE TABLE s (id TEXT, title TEXT)")
    db.execute("INSERT INTO s VALUES (?, ?)", ("ses_ABC123", PRIVATE))
    db.commit()
    db.close()
    return src


def test_a_folder_is_scrubbed_renamed_and_checked(tmp_path: Path) -> None:
    src = make_agent_folder(tmp_path)
    out = tmp_path / "fixture"
    report = scrub_tree(src, out, TextScrubber(home=HOME, salt=b"s"), ["acme"])
    assert report.leftovers == []
    assert not (out / "auth.json").exists()
    assert any("auth.json" in line for line in report.skipped)
    assert any("notes.bin" in line for line in report.skipped)
    assert (out / "settings.json").is_file()
    assert (out / "opencode.db").is_file()
    names = [p.relative_to(out).as_posix() for p in out.rglob("*")]
    assert not any("alice" in n.lower() or "acme" in n.lower() for n in names)
    assert find_leftovers(out, TextScrubber(home=HOME), ["acme"]) == []


def test_the_source_is_never_changed(tmp_path: Path) -> None:
    src = make_agent_folder(tmp_path)
    before = {p: p.read_bytes() for p in src.rglob("*") if p.is_file()}
    scrub_tree(src, tmp_path / "fixture", TextScrubber(home=HOME, salt=b"s"))
    assert {p: p.read_bytes() for p in src.rglob("*") if p.is_file()} == before


def test_leftovers_remove_the_output_and_are_reported(tmp_path: Path) -> None:
    src = tmp_path / "agent"
    src.mkdir()
    (src / "log.txt").write_text("x")
    out = tmp_path / "fixture"
    # A word the scrubber has no way of knowing is private, supplied through --also, but that survives in a
    # structural field: a model name.
    (src / "meta.json").write_text(json.dumps({"model": "claude-acmecorp-1"}))
    report = scrub_tree(src, out, TextScrubber(home=HOME, salt=b"s"), ["acmecorp"])
    assert report.leftovers
    assert not out.exists()


def test_refuses_a_non_empty_target(tmp_path: Path) -> None:
    src = make_agent_folder(tmp_path)
    out = tmp_path / "fixture"
    out.mkdir()
    (out / "x").write_text("x")
    with pytest.raises(FileExistsError):
        scrub_tree(src, out, TextScrubber(home=HOME))


def test_cli_command_reports_clean_and_failure(tmp_path: Path) -> None:
    src = make_agent_folder(tmp_path)
    ok = runner.invoke(app, ["dev", "scrub", str(src), str(tmp_path / "ok"), "--home", HOME, "--also", "acme"])
    assert ok.exit_code == 0, ok.output
    assert "clean:" in ok.output
    (src / "meta.json").write_text(json.dumps({"model": "claude-acmecorp-1"}))
    bad = runner.invoke(app, ["dev", "scrub", str(src), str(tmp_path / "bad"), "--home", HOME, "--also", "acmecorp"])
    assert bad.exit_code == 1
    assert "still holds private data" in bad.output
    assert not (tmp_path / "bad").exists()


def test_file_names_keep_known_affixes_and_hide_everything_else(tmp_path: Path) -> None:
    from tether.devtools.scrub_tree import _target_name

    s = TextScrubber(home=HOME, salt=b"s")
    uid = "0d04ac5e-7f04-4c5f-a934-56ec978ecfe4"
    ok = _target_name(s, f"rollout-2026-12-14T10-00-00-{uid}.jsonl")
    assert ok.startswith("rollout-2026-12-14T10-00-00-")
    assert ok.endswith(".jsonl")
    assert uid not in ok
    for private in (f"acme-billing-{uid}.jsonl", f"{uid}-alice-notes.md", f"local_{uid}.secret-project"):
        assert "acme" not in _target_name(s, private)
        assert "alice" not in _target_name(s, private)
        assert "secret" not in _target_name(s, private)
    assert _target_name(s, uid) != uid


def test_leftover_check_sees_utf16_json_escaped_and_lookalike_emails(tmp_path: Path) -> None:
    out = tmp_path / "fixture"
    out.mkdir()
    s = TextScrubber(home=HOME, salt=b"s")
    (out / "wide.txt").write_bytes("path /home/alice/x".encode("utf-16-le"))
    (out / "escaped.json").write_text('{"p": "\\/home\\/alice\\/code"}')
    (out / "mail.txt").write_text("bob@example.com.evil.dz")
    (out / "fine.txt").write_text("user1@example.com")
    found = "\n".join(find_leftovers(out, s))
    assert "wide.txt" in found
    assert "escaped.json" in found
    assert "mail.txt" in found
    assert "fine.txt" not in found


def test_skill_front_matter_keys_survive_and_values_do_not(tmp_path: Path) -> None:
    src = tmp_path / "agent" / "skills" / "acme-review"
    src.mkdir(parents=True)
    (src / "SKILL.md").write_text(
        "---\nname: acme-review\ndescription: Review Acme billing diffs\n---\n# Acme review\nSteps\n"
    )
    out = tmp_path / "fixture"
    report = scrub_tree(src.parent.parent, out, TextScrubber(home=HOME, salt=b"s"), ["acme"])
    assert report.leftovers == []
    scrubbed = next(out.rglob("SKILL.md")).read_text()
    assert scrubbed.startswith("---\nname: ")
    assert "\ndescription: " in scrubbed
    assert "acme" not in scrubbed.lower()
    assert scrubbed.count("---") == 2


def test_small_files_without_a_known_type_are_scrubbed_not_dropped(tmp_path: Path) -> None:
    src = tmp_path / "agent"
    src.mkdir()
    (src / "archived-sessions.idx").write_text(
        '{"v":1,"ids":["0d04ac5e-7f04-4c5f-a934-56ec978ecfe4"],"note":"alice private"}'
    )
    (src / "deleted_0d04ac5e-7f04-4c5f-a934-56ec978ecfe4").write_text("1797000000000")
    (src / "blob.dat").write_bytes(b"\xff\xfe\x00\x01")
    report = scrub_tree(src, tmp_path / "out", TextScrubber(home=HOME, salt=b"s"))
    assert report.leftovers == []
    names = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert "archived-sessions.idx" in names
    assert any(n.startswith("deleted_") for n in names)
    assert not any("0d04ac5e" in n for n in names)
    assert "blob.dat" not in names
    assert any("blob.dat" in line for line in report.skipped)


def test_agent_folder_names_and_bare_uuid_files_are_kept_or_replaced_correctly(tmp_path: Path) -> None:
    from tether.devtools.scrub_tree import _target_name

    s = TextScrubber(home=HOME, salt=b"s")
    uid = "0d04ac5e-7f04-4c5f-a934-56ec978ecfe4"
    for name in ("Claude", "claude-code-sessions", "scratch-workspaces", ".claude", "projects"):
        assert _target_name(s, name) == name
    out = _target_name(s, f"{uid}.jsonl")
    assert out.endswith(".jsonl")
    assert uid not in out
    assert len(out) == len(f"{uid}.jsonl")


def test_the_skills_folder_keeps_its_name_but_each_skill_folder_is_renamed(tmp_path: Path) -> None:
    skill = tmp_path / "agent" / "skills" / "acme-billing-helper"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: helper\ndescription: does things\n---\nBody\n")
    out = tmp_path / "fixture"
    report = scrub_tree(tmp_path / "agent", out, TextScrubber(home=HOME, salt=b"s"), ["acme"])
    assert report.leftovers == []
    [renamed] = (out / "skills").iterdir()
    assert renamed.name != "acme-billing-helper"
    assert (renamed / "SKILL.md").is_file()
