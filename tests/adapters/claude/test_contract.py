"""The shared adapter contract, run against the scrubbed Claude fixture: once for the CLI profile and once for a
Desktop account."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tether.adapters.base import AgentAdapter
from tether.adapters.claude.adapter import Adapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.identity import Profile


class ClaudeContract(AdapterContract):
    @pytest.fixture
    def adapter(self, fixture_home: Callable[..., Path]) -> AgentAdapter:
        return Adapter(home=fixture_home("claude/2.1.339"), env={}, platform="linux")


class TestClaudeConfigFolder(ClaudeContract):
    pass


class TestClaudeDesktopAccount(ClaudeContract):
    @pytest.fixture
    def profile(self, adapter: AgentAdapter) -> Profile:
        return next(p for p in adapter.detect() if p.kind == "desktop-account")
