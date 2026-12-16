import pytest
from argon2 import PasswordHasher

from tether.services.auth.passwords import (
    MAX_LENGTH,
    MIN_LENGTH,
    PasswordPolicyError,
    Passwords,
    base_words,
    check_policy,
    common_passwords,
)

CHEAP = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


def fullwidth(text: str) -> str:
    """The full-width form of ASCII text, as an East Asian keyboard layout can produce it."""
    return "".join(chr(ord(c) + 0xFEE0) if "!" <= c <= "~" else c for c in text)


def reason(password: str, username: str | None = None) -> str | None:
    try:
        check_policy(password, username)
    except PasswordPolicyError as error:
        return error.reason
    return None


@pytest.mark.parametrize(
    "password",
    [
        "correct horse battery staple",
        "T3ther-hub is mine!",
        "a" * 5 + "bcdef" + "xyz" * 3,
        "zażółć gęślą jaźń 2026",
        "😀" * 4 + "abcdefgh",
    ],
)
def test_good_passwords_pass(password: str) -> None:
    assert reason(password) is None


def test_the_length_limits() -> None:
    assert reason("x7Qp2" * 2) == "too_short"
    assert reason("x7Qp2m9Zk4Lw"[: MIN_LENGTH - 1]) == "too_short"
    assert reason("x7Qp2m9Zk4Lw") is None
    assert reason(("x7Qp2m9Zk4Lw" * 30)[:MAX_LENGTH]) is None
    assert reason(("x7Qp2m9Zk4Lw" * 30)[: MAX_LENGTH + 1]) == "too_long"


def test_length_counts_characters_after_normalisation() -> None:
    assert reason(fullwidth("x7Qp2m9Zk4Lw")) is None  # full-width form of an acceptable password
    assert reason(fullwidth("password1234")) == "too_common"


@pytest.mark.parametrize(
    "password",
    [
        "password1234",
        "PASSWORD1234",
        "Password!1234",
        "qwertyuiop12",
        "letmein12345",
        "correcthorsebatterystaple",
        "1q2w3e4r5t6y",
        "P@ssw0rd1234",
    ],
)
def test_common_passwords_are_refused_whatever_the_case_or_trailing_characters(password: str) -> None:
    assert reason(password) == "too_common"


@pytest.mark.parametrize("password", ["Welcome-2026-2026", "!!admin!!1234!!", "Tether_2026_2026", "Claude123456789"])
def test_a_common_word_wrapped_in_digits_and_punctuation_is_refused(password: str) -> None:
    assert reason(password) == "too_common"


@pytest.mark.parametrize(
    "password",
    [
        "aaaaaaaaaaaa",
        "121212121212",
        "123456789012",
        "abcdefghijkl",
        "987654321098",
        "456789012345",
        "abcabcabcabc",
        "zyxwvutsrqpo",
        "abababababab",
    ],
)
def test_runs_and_repeats_are_refused(password: str) -> None:
    assert reason(password) == "too_simple"


def test_the_username_may_not_appear_in_the_password() -> None:
    assert reason("my-name-is-yasser-2026", "Yasser") == "contains_username"
    assert reason("my-name-is-yasser-2026", "ya") is None, "a very short username is not worth checking"
    assert reason("my-name-is-yasser-2026") is None


def test_the_word_lists_load_and_hold_only_lower_case_entries() -> None:
    passwords, words = common_passwords(), base_words()
    assert len(passwords) > 100
    assert len(words) > 50
    assert all(p == p.lower() for p in passwords | words)
    assert "password1234" in passwords
    assert {"password", "tether"} <= words


def test_a_hash_verifies_only_the_same_password() -> None:
    service = Passwords(CHEAP)
    stored = service.hash("correct horse battery staple")
    assert stored.startswith("$argon2id$")
    assert service.verify(stored, "correct horse battery staple").ok is True
    assert service.verify(stored, "correct horse battery stapl").ok is False
    assert service.verify(stored, "").ok is False


def test_the_same_password_hashes_differently_each_time() -> None:
    service = Passwords(CHEAP)
    assert service.hash("correct horse battery staple") != service.hash("correct horse battery staple")


def test_unicode_forms_of_one_password_verify() -> None:
    service = Passwords(CHEAP)
    stored = service.hash("café au lait 2026")  # 'é' as one character
    assert service.verify(stored, "café au lait 2026").ok is True  # 'e' plus a combining accent


def test_a_malformed_or_foreign_hash_and_absurd_input_are_just_wrong() -> None:
    service = Passwords(CHEAP)
    assert service.verify("not-a-hash", "whatever-password").ok is False
    assert service.verify("", "whatever-password").ok is False
    assert service.verify("$2b$12$abcdefghijklmnopqrstuuABCDEFGHIJKLMNOPQRSTUVWXYZ01234", "pw").ok is False
    assert service.verify(service.hash("correct horse battery staple"), "x" * 100_000).ok is False


def test_an_outdated_hash_is_replaced_on_a_successful_login_only() -> None:
    old = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1).hash("correct horse battery staple")
    current = Passwords(PasswordHasher(time_cost=2, memory_cost=16, parallelism=1))
    wrong = current.verify(old, "another long password!")
    assert (wrong.ok, wrong.new_hash) == (False, None)
    right = current.verify(old, "correct horse battery staple")
    assert right.ok is True
    assert right.new_hash is not None
    assert current.verify(right.new_hash, "correct horse battery staple") == type(right)(True, None)


def test_a_current_hash_is_not_rehashed() -> None:
    service = Passwords(CHEAP)
    assert service.verify(service.hash("correct horse battery staple"), "correct horse battery staple").new_hash is None


def test_the_default_hasher_is_argon2id_with_the_rfc_9106_low_memory_profile() -> None:
    stored = Passwords().hash("correct horse battery staple")
    assert "$argon2id$" in stored
    assert "m=65536,t=3,p=4" in stored


def test_verifying_nothing_takes_a_real_verification_and_never_raises() -> None:
    service = Passwords(CHEAP)
    service.verify_nothing("anything")
    service.verify_nothing("x" * 100_000)
    assert service._dummy is not None
