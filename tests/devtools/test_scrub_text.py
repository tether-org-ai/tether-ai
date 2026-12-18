from pathlib import Path

from tether.devtools.scrub_text import REDACTED, TextScrubber
from tether.devtools.scrub_tree import scrub_tree

HOME = "/home/alice"


def scrubber() -> TextScrubber:
    return TextScrubber(home=HOME, salt=b"test-salt")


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
    assert out.endswith(".py")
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


def test_structural_values_are_kept_by_field_name() -> None:
    s = scrubber()
    for key, value in [
        ("type", "tool_use"), ("role", "assistant"), ("entrypoint", "cli"), ("model", "claude-opus-5-5"),
        ("version", "2.1.339"), ("timestamp", "2026-12-14T10:00:00.123Z"), ("name", "Bash"), ("status", "applied"),
    ]:  # fmt: skip
        assert s.text(value, key) == value


def test_unknown_identifier_like_values_are_not_kept() -> None:
    s = scrubber()
    for value in ["acme-billing-api", "db.internal.acme.dz:5432", "https://git.acme.dz/team/repo", "customer_4711"]:
        assert s.text(value, "title") != value
        assert s.text(value) != value


def test_hashes_stay_only_in_hash_fields() -> None:
    s = scrubber()
    sha = "a" * 64
    assert s.text(sha, "contentHash") == sha
    assert s.text(sha, "note") != sha


def test_ids_keep_their_prefix_and_length_but_not_their_value() -> None:
    s = scrubber()
    out = s.text("ses_AbC123xyz987", "sessionId")
    assert out.startswith("ses_")
    assert len(out) == len("ses_AbC123xyz987")
    assert out != "ses_AbC123xyz987"
    assert out == s.text("ses_AbC123xyz987", "sessionId")


def test_more_secret_shapes_and_url_credentials() -> None:
    s = scrubber()
    for secret in [
        "sk_live_" + "a1b2c3d4e5f6a7b8c9d0",
        "AIza" + "x" * 35,
        "npm_" + "y" * 36,
        "xoxe-1234-abcdef",
    ]:
        assert s.text(secret) == REDACTED
    out = s.text("clone https://alice:hunter2@git.acme.dz/team/repo.git now")
    assert "hunter2" not in out
    assert "alice" not in out
    assert "sk-" + "z" * 24 not in s.text("my key is sk-" + "z" * 24 + " ok")
    assert s.text("Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MGFiY2RlZmdoaWprbG1ub3A=") == REDACTED


def test_different_salts_give_different_output() -> None:
    assert TextScrubber(home=HOME, salt=b"one").text("private words") != TextScrubber(home=HOME, salt=b"two").text(
        "private words"
    )
    assert TextScrubber(home=HOME).salt != TextScrubber(home=HOME).salt  # random by default


def test_identifier_containing_the_username_is_not_kept() -> None:
    assert "alice" not in scrubber().text("alice-laptop")


def test_model_names_are_kept_only_in_model_fields() -> None:
    s = scrubber()
    assert s.text("claude-opus-5-5", "model") == "claude-opus-5-5"
    assert s.text("claude-acme-internal-7", "title") != "claude-acme-internal-7"


def test_structural_fields_keep_words_only() -> None:
    s = scrubber()
    assert s.text("bypassPermissions", "permissionMode") == "bypassPermissions"
    assert s.text("a1B2c3D4e5F6g7H8", "type") != "a1B2c3D4e5F6g7H8"
    assert s.text("acme-customer-42", "type") != "acme-customer-42"


def test_scrambled_text_never_spells_a_forbidden_word_or_looks_like_an_email() -> None:
    s = TextScrubber(home=HOME, salt=b"test-salt", avoid=("iris", "acme"))
    sample = " ".join(f"word{i} contact: person{i}@corp.dz and acme or IRIS notes" for i in range(60))
    out = s.text(sample)
    assert "@" not in out
    for word in ("iris", "acme", "alice"):
        assert word not in out.lower()


def test_fields_named_like_a_key_are_redacted_whole() -> None:
    s = scrubber()
    for name in ("turnAttributionKey", "apiKey", "sort_key", "cacheKey"):
        assert s.text("a1B2c3D4e5F6g7H8i9J0", name) == REDACTED
    assert s.text("workbench.panel", "key") != REDACTED  # a plain "key" is a key name, not a secret


def test_prefixed_ids_keep_their_prefix_and_stay_linkable() -> None:
    s = scrubber()
    uid = "0d04ac5e-7f04-4c5f-a934-56ec978ecfe4"
    out = s.text(f"local_{uid}", "sessionId")
    assert out.startswith("local_")
    assert out == f"local_{s.uuid(uid)}"  # the same replacement as the bare id inside a file name
    assert out != REDACTED
    assert s.text(f"agent-{uid}") == f"agent-{s.uuid(uid)}"


def test_api_ids_keep_their_prefix_and_pair_up_after_scrubbing() -> None:
    s = scrubber()
    call, result = s.text("toolu_01A09q90qw90lq917835lq9", "id"), s.text("toolu_01A09q90qw90lq917835lq9", "tool_use_id")
    assert call == result  # a tool call and its result still match
    assert call.startswith("toolu_")
    assert len(call) == len("toolu_01A09q90qw90lq917835lq9")
    assert "01A09q90qw90lq917835lq9" not in call
    assert s.text("toolu_01A09q90qw90lq917835lq9x", "id") != call
    assert s.text("msg_01XFDUDYJgAACzvnptvVoYEL", "id").startswith("msg_")


def test_the_tags_codex_wraps_its_own_messages_in_survive_the_scramble() -> None:
    s = TextScrubber(home="/home/alice", salt=b"test-salt")
    out = s.prose("<environment_context>\n  <cwd>/work</cwd>\n</environment_context>")
    assert out.startswith("<environment_context>\n")
    assert out.endswith("</environment_context>")
    assert "/work" not in out
    heading = s.prose("# AGENTS.md instructions for /home/alice/code\n\nBe brief.")
    assert heading.startswith("# AGENTS.md instructions ")
    assert "alice" not in heading
    assert "Be brief" not in heading


def test_date_folders_keep_their_names(tmp_path: Path) -> None:
    source, target = tmp_path / "src", tmp_path / "out"
    (source / "sessions" / "2026" / "12" / "03").mkdir(parents=True)
    (source / "sessions" / "2026" / "12" / "03" / "notes.txt").write_text("private words", encoding="utf-8")

    scrub_tree(source, target, TextScrubber(home="/home/alice", salt=b"test-salt"))

    assert [p.relative_to(target).as_posix() for p in target.rglob("*.txt")] == ["sessions/2026/12/03/dir1.txt"]
