from tether.devtools.scrub_text import REDACTED, TextScrubber

HOME = "/home/alice"


def scrubber() -> TextScrubber:
    return TextScrubber(home=HOME)


def test_same_input_same_output_across_scrubbers() -> None:
    assert scrubber().text("Fix the flaky test please") == scrubber().text("Fix the flaky test please")


def test_prose_keeps_shape_but_not_words() -> None:
    original = "Fix the flaky OAuth test.\nIt fails 1 in 5 runs!"
    out = scrubber().text(original)
    assert len(out) == len(original)
    assert out.count("\n") == 1
    assert out[-1] == "!"
    assert "flaky" not in out
    assert "OAuth" not in out
    assert [c.isupper() for c in out] == [c.isupper() for c in original]


def test_uuids_are_replaced_consistently_and_keep_their_shape() -> None:
    s = scrubber()
    uid = "0d04ac5e-7f04-4c5f-a934-56ec978ecfe4"
    out = s.text(uid)
    assert out != uid
    assert out == s.text(uid)
    assert len(out) == 36
    assert out.count("-") == 4


def test_emails_become_numbered_example_addresses() -> None:
    s = scrubber()
    assert s.text("alice@corp.dz") == "user1@example.com"
    assert s.text("bob@corp.dz") == "user2@example.com"
    assert s.text("ALICE@corp.dz") == "user1@example.com"


def test_home_paths_are_anonymised_but_dot_folders_kept() -> None:
    s = scrubber()
    out = s.text("/home/alice/Documents/Github/IRIS-Split/src/app.py")
    assert out.startswith("/home/user/Documents/")
    assert "alice" not in out
    assert "IRIS" not in out
    assert out.endswith("/src/dir2.py") or out.endswith(".py")
    assert s.text("/home/alice/.claude/projects") == "/home/user/.claude/projects"


def test_claude_encoded_project_folders() -> None:
    out = scrubber().text("-home-alice-Documents-Github-IRIS-Split")
    assert out.startswith("-home-user-")
    assert "alice" not in out
    assert "IRIS" not in out


def test_secrets_by_field_name_or_by_shape() -> None:
    s = scrubber()
    assert s.text("anything", key="accessToken") == REDACTED
    assert s.text("sk-ant-api03-abcdefghijklmnopqrstuvwxyz") == REDACTED
    assert s.text("ghp_" + "a" * 36) == REDACTED
    assert s.text("Bearer abc.def.ghi") == REDACTED


def test_identifiers_that_parsers_need_are_kept() -> None:
    s = scrubber()
    for value in ["assistant", "tool_use", "claude-opus-5-5", "2.1.339", "2026-12-14T10:00:00.123Z", "Bash", "cli"]:
        assert s.text(value) == value
    sha = "a" * 64
    assert s.text(sha) == sha


def test_identifier_containing_the_username_is_not_kept() -> None:
    assert "alice" not in scrubber().text("alice-laptop")
