"""Password rules and hashing (SDD 11.2, FR-AUTH-03, NFR-SEC-04).

- 12 to 256 characters, any characters, Unicode normalised (NFKC) before use so the same password typed on another
  keyboard layout or OS still matches.
- Refused: passwords on the built-in common list, a common word with only digits and punctuation added, runs such as
  `123456789012` or `abcdefghijkl`, passwords with one or two distinct characters, and the username.
- Stored as an Argon2id hash. `verify` says when the stored hash used older parameters, so the caller rewrites it
  while it has the password in hand.
"""

import re
import secrets
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from typing import Literal

from argon2 import PasswordHasher, profiles
from argon2.exceptions import InvalidHashError, VerificationError

MIN_LENGTH = 12
MAX_LENGTH = 256
COMMON_FILE = Path(__file__).with_name("common_passwords.txt")
BASE_WORDS_FILE = Path(__file__).with_name("base_words.txt")

Reason = Literal["too_short", "too_long", "too_common", "too_simple", "contains_username"]
MESSAGES: dict[Reason, str] = {
    "too_short": f"Use at least {MIN_LENGTH} characters.",
    "too_long": f"Use at most {MAX_LENGTH} characters.",
    "too_common": "This password is too common. Use a few unrelated words or a password manager.",
    "too_simple": "This password is too simple: a run or a repeated pattern.",
    "contains_username": "The password must not contain the username.",
}


class PasswordPolicyError(ValueError):
    def __init__(self, reason: Reason) -> None:
        super().__init__(MESSAGES[reason])
        self.reason = reason


def normalise(password: str) -> str:
    return unicodedata.normalize("NFKC", password)


def _read_list(path: Path) -> frozenset[str]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip().lower() for line in lines if line.strip() and not line.startswith("#"))


@lru_cache(maxsize=1)
def common_passwords() -> frozenset[str]:
    """The most guessed passwords of 12 or more characters."""
    return _read_list(COMMON_FILE)


@lru_cache(maxsize=1)
def base_words() -> frozenset[str]:
    """Words that make a password guessable whatever digits or punctuation are added to them."""
    return _read_list(BASE_WORDS_FILE)


def _is_run(text: str) -> bool:
    """Every character one step from the last, up or down: abcdefghijkl, 987654321098. Digits wrap from 9 to 0.
    Only called on text that already passed the minimum length."""
    if text.isdigit():
        steps = {(ord(b) - ord(a)) % 10 for a, b in pairwise(text)}
        return steps <= {1} or steps <= {9}
    steps = {ord(b) - ord(a) for a, b in pairwise(text)}
    return steps <= {1} or steps <= {-1}


def _is_repeating(text: str) -> bool:
    """One block repeated, such as abcabcabcabc or 12341234."""
    return any(
        len(text) % size == 0 and text == text[:size] * (len(text) // size) for size in range(1, len(text) // 2 + 1)
    )


def check_policy(password: str, username: str | None = None) -> None:
    """Raise PasswordPolicyError for a password that breaks the rules; return None for an acceptable one."""
    text = normalise(password)
    if len(text) < MIN_LENGTH:
        raise PasswordPolicyError("too_short")
    if len(text) > MAX_LENGTH:
        raise PasswordPolicyError("too_long")
    lowered = text.lower()
    if username and len(username) >= 3 and username.lower() in lowered:
        raise PasswordPolicyError("contains_username")
    letters = re.sub(r"[^a-zà-ÿ]", "", lowered)
    if len(set(lowered)) <= 2 or _is_run(lowered) or _is_repeating(lowered):
        raise PasswordPolicyError("too_simple")
    if lowered in common_passwords() or letters in base_words():
        raise PasswordPolicyError("too_common")


@dataclass(frozen=True)
class Verified:
    ok: bool
    new_hash: str | None = None
    """Set when the password was right but the stored hash is outdated: store this one instead."""


class Passwords:
    """Argon2id hashing with the RFC 9106 low-memory profile (64 MiB, 3 passes). Tests pass a cheaper hasher."""

    def __init__(self, hasher: PasswordHasher | None = None) -> None:
        self.hasher = hasher or PasswordHasher.from_parameters(profiles.RFC_9106_LOW_MEMORY)
        self._dummy: str | None = None

    def hash(self, password: str) -> str:
        return self.hasher.hash(normalise(password))

    def verify(self, stored_hash: str, password: str) -> Verified:
        """Never raises: a wrong password, a malformed hash and an absurdly long input all give `ok=False`."""
        if len(password) > MAX_LENGTH * 4:  # not worth hashing; no real password is this long
            return Verified(False)
        try:
            self.hasher.verify(stored_hash, normalise(password))
        except (VerificationError, InvalidHashError):
            return Verified(False)
        rehash = self.hash(password) if self.hasher.check_needs_rehash(stored_hash) else None
        return Verified(True, rehash)

    def verify_nothing(self, password: str) -> None:
        """Spend the same time as a real verification, for a sign-in that names no admin (SDD 11.2)."""
        if self._dummy is None:
            self._dummy = self.hasher.hash("tether-dummy-password-for-timing")
        self.verify(self._dummy, password)


def generate_password() -> str:
    """A random password that passes the policy: 24 characters from a URL-safe alphabet, about 140 bits."""
    while True:
        candidate = secrets.token_urlsafe(18)
        try:
            check_policy(candidate)
        except PasswordPolicyError:  # rare: a run of one character, say
            continue
        return candidate
