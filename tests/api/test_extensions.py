import json
import re
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import structlog.testing
from fastapi.testclient import TestClient

from tests.api.conftest import Api, signed_in_api
from tether.adapters.claude.adapter import Adapter as ClaudeAdapter
from tether.adapters.registry import LoadedAdapter, Registry
from tether.infra.settings import HomeMap

GITHUB_TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"  # gitleaks:allow
OTHER_TOKEN = "ghp_zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz"  # gitleaks:allow
HEADER_SECRET = "Bearer hdr-secret-value-123456"  # gitleaks:allow
ARG_SECRET = "arg-secret-value-987654"  # gitleaks:allow
URL_PASSWORD = "urlpassword4321"  # gitleaks:allow
ALL_SECRETS = [GITHUB_TOKEN, OTHER_TOKEN, HEADER_SECRET, ARG_SECRET, URL_PASSWORD]


def edit_json(path: Path, change: Callable[[dict[str, Any]], None]) -> None:
    data = json.loads(path.read_text()) if path.exists() else {}
    change(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def github(token: str) -> dict[str, Any]:
    return {
        "command": "npx",
        "args": ["-y", "@scope/github", "--token", ARG_SECRET],
        "env": {"GITHUB_TOKEN": token, "MODE": "fast"},
    }


DOCS = {
    "type": "http",
    "url": f"https://user:{URL_PASSWORD}@docs.example.com/mcp",
    "headers": {"Authorization": HEADER_SECRET},
}


@pytest.fixture
def extensions(fixture_home: Callable[..., Path], tmp_path: Path) -> Iterator[Api]:
    """The fixture home with two MCP config files (Claude Code's and Desktop's) and skills in two projects."""
    home = fixture_home("claude/2.1.339")
    desktop = home / ".config" / "Claude" / "claude_desktop_config.json"
    proj_a, proj_b = tmp_path / "proj-a", tmp_path / "proj-b"
    skill = next((home / ".claude" / "skills").iterdir())
    for project in (proj_a, proj_b):
        shutil.copytree(skill, project / ".claude" / "skills" / skill.name)
    (proj_b / ".claude" / "skills" / skill.name / "SKILL.md").write_text(
        (skill / "SKILL.md").read_text() + "\nAn extra line that makes this copy differ.\n"
    )
    shutil.copytree(skill, proj_a / ".claude" / "skills" / "only-here")
    only = proj_a / ".claude" / "skills" / "only-here" / "SKILL.md"
    only.write_text(re.sub(r"^name: .*$", "name: only-here", only.read_text(), count=1, flags=re.MULTILINE))

    def claude_json(data: dict[str, Any]) -> None:
        data["mcpServers"] = {"github": github(GITHUB_TOKEN), "docs": DOCS}
        data["projects"][str(proj_a)] = {}
        data["projects"][str(proj_b)] = {}

    edit_json(home / ".claude.json", claude_json)
    edit_json(desktop, lambda data: data.update(mcpServers={"github": github(OTHER_TOKEN), "docs": DOCS}))
    adapter = ClaudeAdapter(home=home, env={}, platform="linux")
    registry = Registry(adapters={"claude": LoadedAdapter("claude", adapter, set(adapter.capabilities))})
    with signed_in_api(registry, tmp_path, home) as api:
        yield api


def states(matrix: dict[str, Any], name: str) -> list[str]:
    row = next(r for r in matrix["rows"] if r["name"] == name)
    return [row["cells"][c["id"]]["state"] for c in matrix["columns"]]


def test_both_matrices_need_a_session(extensions: Api) -> None:
    signed_out = TestClient(extensions.client.app, base_url="http://localhost")
    for path in ("/api/skills", "/api/mcp", "/api/skills/x", "/api/mcp/x"):
        assert signed_out.get(path).status_code == 401, path
    assert signed_out.post("/api/mcp/reveal", json={"key": "x", "field": "url"}).status_code == 401


def test_skills_form_a_matrix_with_same_differs_and_absent(extensions: Api) -> None:
    matrix = extensions.client.get("/api/skills").json()
    columns = {c["path"].split("/")[-3]: c for c in matrix["columns"] if c["scope"] == "project"}
    assert set(columns) == {"proj-a", "proj-b"}
    assert columns["proj-a"]["agent_names"] == ["Claude"]
    assert columns["proj-a"]["project"].endswith("proj-a")
    names = [r["name"] for r in matrix["rows"]]
    assert "only-here" in names
    ordered = [c["id"] for c in matrix["columns"]]
    shared = next(r for r in matrix["rows"] if r["name"] != "only-here")
    cells = {path: shared["cells"][columns[path]["id"]]["state"] for path in columns}
    assert sorted(cells.values()) == ["differs", "same"], "the same skill in two projects, one edited"
    assert set(states(matrix, "only-here")) == {"absent", "same"}
    assert all(set(r["cells"]) == set(ordered) for r in matrix["rows"]), "every row has a cell for every column"
    assert (
        next(r for r in matrix["rows"] if r["name"] == "only-here")["cells"][columns["proj-a"]["id"]]["state"] == "same"
    )


def test_a_skill_in_detail_has_its_files_and_text_and_does_not_follow_links(extensions: Api) -> None:
    matrix = extensions.client.get("/api/skills").json()
    cell = next(c for r in matrix["rows"] if r["name"] == "only-here" for c in r["cells"].values() if c["key"])
    skill_dir = Path(extensions.client.get(f"/api/skills/{cell['key']}").json()["path"])
    (skill_dir / "outside").symlink_to("/etc")
    body = extensions.client.get(f"/api/skills/{cell['key']}").json()
    assert body["name"] == "only-here"
    assert body["agent_name"] == "Claude"
    assert body["exists"] is True
    kinds = {e["path"]: e["kind"] for e in body["tree"]}
    assert kinds["SKILL.md"] == "file"
    assert kinds["outside"] == "link", "a link is listed, never entered"
    assert not any(p.startswith("outside/") for p in kinds)
    assert body["skill_md"].startswith("---")
    assert extensions.client.get("/api/skills/nope").status_code == 404


def test_a_skill_whose_folder_is_gone_is_still_described(extensions: Api) -> None:
    matrix = extensions.client.get("/api/skills").json()
    cell = next(c for r in matrix["rows"] if r["name"] == "only-here" for c in r["cells"].values() if c["key"])
    path = Path(extensions.client.get(f"/api/skills/{cell['key']}").json()["path"])
    shutil.rmtree(path)
    body = extensions.client.get(f"/api/skills/{cell['key']}").json()
    assert (body["exists"], body["tree"], body["skill_md"]) == (False, [], None)


def test_mcp_servers_form_a_matrix_per_config_file(extensions: Api) -> None:
    matrix = extensions.client.get("/api/mcp").json()
    user_columns = [c for c in matrix["columns"] if c["scope"] == "user"]
    assert len(user_columns) == 2, "Claude Code's .claude.json and Claude Desktop's config are two places"
    assert {c["path"].split("/")[-1] for c in user_columns} == {".claude.json", "claude_desktop_config.json"}
    assert sorted(states(matrix, "github")) == ["differs", "same"], "same server, different token"
    assert states(matrix, "docs") == ["same", "same"]
    cell = matrix["rows"][0]["cells"][user_columns[0]["id"]]
    assert set(cell["detail"]) == {"transport", "enabled"}


def test_one_server_is_shown_with_every_secret_masked(extensions: Api) -> None:
    matrix = extensions.client.get("/api/mcp").json()
    key = next(c["key"] for r in matrix["rows"] if r["name"] == "github" for c in r["cells"].values() if c["key"])
    body = extensions.client.get(f"/api/mcp/{key}").json()
    assert (body["name"], body["command"], body["transport"], body["enabled"]) == ("github", "npx", "stdio", True)
    assert body["args"] == ["-y", "@scope/github", "--token", "••••7654"]
    assert list(body["env"]) == ["GITHUB_TOKEN", "MODE"]
    assert body["env"]["GITHUB_TOKEN"].startswith("••••")
    docs = next(c["key"] for r in matrix["rows"] if r["name"] == "docs" for c in r["cells"].values() if c["key"])
    web = extensions.client.get(f"/api/mcp/{docs}").json()
    assert web["url"] == "https://user:••••4321@docs.example.com/mcp"
    assert web["headers"]["Authorization"].startswith("••••")
    assert extensions.client.get("/api/mcp/nope").status_code == 404


def test_no_secret_is_in_any_response_or_in_the_index_file(extensions: Api) -> None:
    client = extensions.client
    seen = [client.get("/api/mcp").text, client.get("/api/skills").text, client.get("/api/system/status").text]
    for row in client.get("/api/mcp").json()["rows"]:
        for cell in row["cells"].values():
            if cell["key"]:
                seen.append(client.get(f"/api/mcp/{cell['key']}").text)
    seen.append(client.get("/api/search", params={"q": "github"}).text)
    for secret in ALL_SECRETS:
        assert not any(secret in text for text in seen), secret
        assert not any(
            secret.encode() in path.read_bytes() for path in extensions.services.data.root.glob("index.db*")
        ), secret


def reveal(client: TestClient, key: str, field: str, name: str = "") -> Any:
    return client.post("/api/mcp/reveal", json={"key": key, "field": field, "name": name})


def server_key(client: TestClient, name: str, column: int = 0) -> str:
    matrix = client.get("/api/mcp").json()
    column_id = [c["id"] for c in matrix["columns"] if c["path"].endswith(".claude.json")][column]
    return str(next(r for r in matrix["rows"] if r["name"] == name)["cells"][column_id]["key"])


def test_reveal_returns_one_value_read_from_the_agents_own_file(extensions: Api) -> None:
    client = extensions.client
    github_key, docs_key = server_key(client, "github"), server_key(client, "docs")
    assert reveal(client, github_key, "env", "GITHUB_TOKEN").json() == {"value": GITHUB_TOKEN}
    assert reveal(client, github_key, "env", "MODE").json() == {"value": "fast"}
    assert reveal(client, github_key, "args", "3").json() == {"value": ARG_SECRET}
    assert reveal(client, docs_key, "headers", "Authorization").json() == {"value": HEADER_SECRET}
    assert reveal(client, docs_key, "url").json() == {"value": f"https://user:{URL_PASSWORD}@docs.example.com/mcp"}


def test_reveal_is_logged_without_the_value(extensions: Api) -> None:
    key = server_key(extensions.client, "github")
    with structlog.testing.capture_logs() as logs:
        assert reveal(extensions.client, key, "env", "GITHUB_TOKEN").status_code == 200
    events = [entry for entry in logs if entry["event"] == "mcp_secret_revealed"]
    assert len(events) == 1
    assert (events[0]["server"], events[0]["field"], events[0]["name"]) == ("github", "env", "GITHUB_TOKEN")
    assert not any(secret in str(logs) for secret in ALL_SECRETS)


def test_reveal_of_something_that_is_not_there_is_not_found(extensions: Api) -> None:
    client = extensions.client
    key, docs = server_key(client, "github"), server_key(client, "docs")
    for body in (
        ("nope", "env", "GITHUB_TOKEN"),
        (key, "env", "NO_SUCH"),
        (key, "headers", "X"),
        (key, "args", "99"),
        (key, "args", "abc"),
        (key, "url", ""),
    ):
        response = reveal(client, *body)
        assert response.status_code == 404, body
        assert response.json()["code"] == "NOT_FOUND"
    assert reveal(client, docs, "url").status_code == 200
    assert reveal(client, key, "colour", "").status_code == 422


def test_reveal_reads_the_file_as_it_is_now_and_a_removed_server_is_not_found(extensions: Api) -> None:
    client = extensions.client
    key = server_key(client, "github")
    config = extensions.home / ".claude.json"
    edit_json(config, lambda d: d["mcpServers"]["github"]["env"].update({"GITHUB_TOKEN": "changed-after-the-scan"}))
    assert reveal(client, key, "env", "GITHUB_TOKEN").json() == {"value": "changed-after-the-scan"}
    edit_json(config, lambda d: d["mcpServers"].pop("github"))
    assert reveal(client, key, "env", "GITHUB_TOKEN").status_code == 404


def test_reveal_refuses_a_page_on_another_origin(extensions: Api) -> None:
    key = server_key(extensions.client, "github")
    response = extensions.client.post(
        "/api/mcp/reveal",
        json={"key": key, "field": "env", "name": "GITHUB_TOKEN"},
        headers={"Origin": "http://evil.example"},
    )
    assert response.status_code == 403
    assert GITHUB_TOKEN not in response.text


def test_skill_and_mcp_paths_are_shown_with_host_paths(extensions: Api) -> None:
    home = extensions.home
    extensions.services.settings.home_map = HomeMap(host=Path("/home/me"), container=home)
    client = extensions.client

    for kind in ("skills", "mcp"):
        matrix = client.get(f"/api/{kind}").json()
        paths = [c["path"] for c in matrix["columns"]]
        assert paths, kind
        assert not any(p.startswith(str(home)) for p in paths), paths
        assert any(p.startswith("/home/me/") for p in paths), paths
        keys = [cell["key"] for row in matrix["rows"] for cell in row["cells"].values() if cell["key"]]
        detail = client.get(f"/api/{kind}/{keys[0]}").json()
        shown = detail["path"] if kind == "skills" else detail["source"]
        assert not shown.startswith(str(home)), shown
