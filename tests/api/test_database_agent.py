"""An agent with every session in one database, next to its credentials, passes the read and the write contract."""

from collections.abc import Callable
from pathlib import Path

import pytest

from tests.adapters.fake_database import TOKEN, DatabaseAdapter, add_message, make_database
from tests.api.conftest import Api
from tests.api.write_contract import WriteContract
from tether.adapters.base import AgentAdapter
from tether.adapters.sdk.contract import AdapterContract
from tether.domain.session import SessionMeta
from tether.engine.guards import PlanRefused


@pytest.fixture
def adapter(tmp_path: Path) -> DatabaseAdapter:
    root = tmp_path / "rowbase"
    root.mkdir()
    make_database(root, sessions=3, messages=5)
    return DatabaseAdapter(root)


class TestReads(AdapterContract):
    @pytest.fixture
    def adapter(self, adapter: DatabaseAdapter) -> AgentAdapter:
        return adapter


class TestWrites(WriteContract):
    SECRETS = (TOKEN,)

    @pytest.fixture
    def adapter(self, adapter: DatabaseAdapter) -> AgentAdapter:
        return adapter

    @pytest.fixture
    def continue_session(self, adapter: DatabaseAdapter) -> Callable[[SessionMeta], None]:
        return lambda meta: add_message(adapter.database, meta.ref.native_id, "and then?")

    def test_the_preview_speaks_of_the_database(self, api: Api, session: SessionMeta) -> None:
        plan = api.services.writes.build("delete", {"session": session.key})
        assert [i.summary for i in plan.preview] == [
            "Remove this session from the agent's database. `tether undo` brings it back."
        ]

    def test_a_message_the_agent_changed_since_the_plan_is_not_edited(
        self, api: Api, adapter: DatabaseAdapter, session: SessionMeta
    ) -> None:
        message = self.read(api, session).messages[0].id
        params = {"session": session.key, "message": message, "text": "mine"}
        first, second = (api.services.writes.build("edit", params) for _ in range(2))
        api.services.writes.apply_now(first)

        with pytest.raises(PlanRefused, match=r"Nothing in agent\.db would change") as refused:
            api.services.writes.apply_now(second)

        assert refused.value.code == "HASH_CONFLICT"
