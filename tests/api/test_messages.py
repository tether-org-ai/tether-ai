from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from tests.adapters.fakes import FakeAdapter
from tests.api.conftest import Api, signed_in_api
from tether.adapters.registry import LoadedAdapter, Registry
from tether.domain.identity import SessionRef
from tether.domain.uir import (
    ImageBlock,
    TextBlock,
    ToolCallBlock,
    ToolResultBlock,
    UIRMessage,
    UIRSession,
    UIRSource,
)
from tether.index.listing import get_listed

START = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
LONG = 450


class LongAdapter(FakeAdapter):
    """One session of 450 messages in a chain, with a fork near the start and a huge image."""

    def read_session(self, ref: SessionRef) -> UIRSession:
        messages: list[UIRMessage] = []
        for i in range(LONG):
            blocks: list[Any] = [TextBlock(text=f"message {i}")]
            if i == 3:
                blocks = [ToolCallBlock(call_id="c1", name="Read", input={"path": "a.py"})]
            if i == 4:
                blocks = [ToolResultBlock(call_id="c1", output="file body")]
            if i == 5:
                blocks = [ImageBlock(media_type="image/png", data_b64="A" * 10_000)]
            messages.append(
                UIRMessage(
                    id=f"m{i}",
                    parent_id=f"m{i - 1}" if i else None,
                    role="user" if i % 2 == 0 else "assistant",
                    timestamp=START + timedelta(minutes=i),
                    blocks=blocks,
                )
            )
        # An older retry that branches off message 1 and never got a continuation.
        messages.append(
            UIRMessage(id="retry", parent_id="m1", role="assistant", timestamp=START, blocks=[TextBlock(text="old")])
        )
        return UIRSession(
            id=ref.key,
            source=UIRSource(agent=self.id, native_id=ref.native_id),
            created_at=START,
            updated_at=START,
            messages=messages,
        )


def long_api(tmp_path: Path) -> Any:
    adapter = LongAdapter(tmp_path)
    registry = Registry(adapters={"fake": LoadedAdapter("fake", adapter, set(adapter.capabilities))})
    return signed_in_api(registry, tmp_path)


def only_key(client: TestClient) -> str:
    return str(client.get("/api/sessions").json()["items"][0]["key"])


def test_messages_come_in_pages_of_200_along_the_active_path(tmp_path: Path) -> None:
    with long_api(tmp_path) as api:
        key = only_key(api.client)
        first = api.client.get(f"/api/sessions/{key}/messages").json()
        assert (first["total"], first["offset"], len(first["items"])) == (LONG, 0, 200)
        assert (first["prev_offset"], first["next_offset"]) == (None, 200)
        assert first["items"][0]["id"] == "m0"
        assert "retry" not in {m["id"] for m in first["items"]}, "a side branch is not on the active path"
        third = api.client.get(f"/api/sessions/{key}/messages", params={"offset": 400}).json()
        assert [m["id"] for m in third["items"]] == [f"m{i}" for i in range(400, LONG)]
        assert (third["next_offset"], third["prev_offset"]) == (None, 200)


def test_a_message_with_a_fork_says_how_many_other_branches_leave_its_parent(tmp_path: Path) -> None:
    with long_api(tmp_path) as api:
        key = only_key(api.client)
        items = {m["id"]: m for m in api.client.get(f"/api/sessions/{key}/messages").json()["items"]}
        assert items["m2"]["other_branches"] == 1, "m2 and the retry both follow m1"
        assert items["m3"]["other_branches"] == 0


def test_around_returns_the_page_that_holds_the_message(tmp_path: Path) -> None:
    with long_api(tmp_path) as api:
        key = only_key(api.client)
        page = api.client.get(f"/api/sessions/{key}/messages", params={"around": "m250"}).json()
        assert page["offset"] == 200
        assert page["focus"] == "m250"
        assert "m250" in [m["id"] for m in page["items"]]
        small = api.client.get(f"/api/sessions/{key}/messages", params={"around": "m250", "limit": 50}).json()
        assert (small["offset"], len(small["items"])) == (250, 50)
        assert small["items"][0]["id"] == "m250"


def test_around_a_message_that_is_not_on_the_active_path_is_not_found(tmp_path: Path) -> None:
    with long_api(tmp_path) as api:
        key = only_key(api.client)
        for target in ("retry", "nope"):
            response = api.client.get(f"/api/sessions/{key}/messages", params={"around": target})
            assert response.status_code == 404
            assert response.json()["code"] == "NOT_FOUND"


def test_blocks_keep_their_shape_but_never_send_image_bytes_or_native_records(tmp_path: Path) -> None:
    with long_api(tmp_path) as api:
        key = only_key(api.client)
        items = {m["id"]: m for m in api.client.get(f"/api/sessions/{key}/messages").json()["items"]}
        assert items["m3"]["blocks"][0] == {
            "type": "tool_call",
            "call_id": "c1",
            "name": "Read",
            "input": {"path": "a.py"},
        }
        assert items["m4"]["blocks"][0]["output"] == "file body"
        image = items["m5"]["blocks"][0]
        assert (image["type"], image["media_type"], image["data_b64"]) == ("image", "image/png", None)
        assert all("native" not in m for m in items.values())


def test_a_bad_page_request_is_refused(tmp_path: Path) -> None:
    with long_api(tmp_path) as api:
        key = only_key(api.client)
        for params in ({"limit": 201}, {"limit": 0}, {"offset": -1}):
            assert api.client.get(f"/api/sessions/{key}/messages", params=params).status_code == 422


def test_the_parsed_session_is_read_once_for_all_its_pages(tmp_path: Path) -> None:
    reads: list[str] = []

    class Counting(LongAdapter):
        def read_session(self, ref: SessionRef) -> UIRSession:
            reads.append(ref.native_id)
            return super().read_session(ref)

    adapter = Counting(tmp_path)
    registry = Registry(adapters={"fake": LoadedAdapter("fake", adapter, set(adapter.capabilities))})
    with signed_in_api(registry, tmp_path) as api:
        key = only_key(api.client)
        reads.clear()  # the scan read it once already
        for offset in (0, 200, 400):
            api.client.get(f"/api/sessions/{key}/messages", params={"offset": offset})
        assert len(reads) == 1


def test_an_unreadable_session_is_a_clear_error(tmp_path: Path) -> None:
    class Broken(LongAdapter):
        broken = False

        def read_session(self, ref: SessionRef) -> UIRSession:
            if self.broken:
                raise OSError("disk gone")
            return super().read_session(ref)

    adapter = Broken(tmp_path)
    registry = Registry(adapters={"fake": LoadedAdapter("fake", adapter, set(adapter.capabilities))})
    with signed_in_api(registry, tmp_path) as api:
        key = only_key(api.client)
        adapter.broken = True
        response = api.client.get(f"/api/sessions/{key}/messages")
        assert response.status_code == 422
        assert response.json()["code"] == "SESSION_UNREADABLE"
        assert "disk gone" in response.json()["detail"]


def test_an_unknown_session_has_no_messages(api_over_fixtures: Api) -> None:
    assert api_over_fixtures.client.get("/api/sessions/0000000000000000/messages").status_code == 404


def test_a_real_fixture_session_shows_its_messages(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    for item in client.get("/api/sessions").json()["items"]:
        page = client.get(f"/api/sessions/{item['key']}/messages").json()
        assert page["total"] >= 1
        assert page["items"][0]["parent_id"] is None
        assert {b["type"] for m in page["items"] for b in m["blocks"]} <= {
            "text",
            "tool_call",
            "tool_result",
            "thinking",
            "image",
        }


def test_export_downloads_markdown_and_the_whole_session_as_uir_json(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    key = client.get("/api/sessions").json()["items"][0]["key"]

    markdown = client.get(f"/api/sessions/{key}/export")
    assert markdown.status_code == 200
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert markdown.headers["content-disposition"].startswith('attachment; filename="')
    assert markdown.headers["content-disposition"].endswith(f'-{key[:6]}.md"')
    assert markdown.text.startswith("# ")
    assert "- **Agent:** Claude" in markdown.text

    uir = client.get(f"/api/sessions/{key}/export", params={"format": "uir"})
    assert uir.status_code == 200
    assert uir.headers["content-type"] == "application/json"
    assert uir.headers["content-disposition"].endswith('.uir.json"')
    parsed = UIRSession.model_validate_json(uir.text)
    assert parsed.id == key
    with api_over_fixtures.services.index() as conn:
        listed = get_listed(conn, key)
    assert listed is not None
    direct = api_over_fixtures.services.reader.read(listed.meta)
    assert parsed == direct, "the export is the session as the adapter read it"


def test_export_refuses_unknown_sessions_and_formats(api_over_fixtures: Api) -> None:
    client = api_over_fixtures.client
    assert client.get("/api/sessions/0000000000000000/export").status_code == 404
    key = client.get("/api/sessions").json()["items"][0]["key"]
    assert client.get(f"/api/sessions/{key}/export", params={"format": "pdf"}).status_code == 422
