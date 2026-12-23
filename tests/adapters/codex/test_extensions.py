from pathlib import Path

from tether.adapters.codex.adapter import Adapter


def home_with(tmp_path: Path, config: str) -> Adapter:
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".codex" / "config.toml").write_text(config, encoding="utf-8")
    return Adapter(home=tmp_path, env={})


def skill(folder: Path, name: str) -> None:
    (folder / name).mkdir(parents=True)
    (folder / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: does {name}\n---\n", encoding="utf-8")


def test_mcp_servers_of_the_home_and_of_trusted_projects(tmp_path: Path) -> None:
    project, other = tmp_path / "app", tmp_path / "other"
    for folder in (project, other):
        (folder / ".codex").mkdir(parents=True)
        (folder / ".codex" / "config.toml").write_text('[mcp_servers.local]\ncommand = "x"\n', encoding="utf-8")
    adapter = home_with(
        tmp_path,
        f"""
[projects."{project}"]
trust_level = "trusted"
[projects."{other}"]
trust_level = "untrusted"
[mcp_servers.node]
command = "node"
args = ["server.js"]
env_vars = ["HOME"]
[mcp_servers.node.env]
API_KEY = "sk-abcdefghijklmnopqrstuvwx"
[mcp_servers.web]
url = "https://example.com/mcp"
enabled = false
[mcp_servers.web.http_headers]
Authorization = "Bearer abcdefghijkl"
[mcp_servers.broken]
startup_timeout_sec = 3
""",
    )

    entries = {(e.scope, e.server.name): e for e in adapter.read_mcp(adapter.detect()[0])}

    assert set(entries) == {("user", "node"), ("user", "web"), ("project", "local")}
    node, web = entries[("user", "node")].server, entries[("user", "web")].server
    assert (node.transport, node.command, node.args) == ("stdio", "node", ["server.js"])
    assert node.env["API_KEY"].get_secret_value().startswith("sk-")
    assert node.extra == {"env_vars": ["HOME"]}
    assert (web.transport, web.enabled) == ("http", False)
    assert web.headers["Authorization"].get_secret_value() == "Bearer abcdefghijkl"
    assert entries[("project", "local")].project == project


def test_a_broken_config_lists_nothing(tmp_path: Path) -> None:
    adapter = home_with(tmp_path, "[mcp_servers.node\n")

    assert adapter.read_mcp(adapter.detect()[0]) == []


def test_global_built_in_and_project_skills(tmp_path: Path) -> None:
    project = tmp_path / "app"
    adapter = home_with(tmp_path, f'[projects."{project}"]\ntrust_level = "untrusted"\n')
    skill(tmp_path / ".codex" / "skills", "review")
    skill(tmp_path / ".codex" / "skills" / ".system", "imagegen")
    skill(project / ".agents" / "skills", "deploy")

    found = adapter.list_skills(adapter.detect()[0])

    assert [(s.scope, s.name) for s in found] == [("global", "review"), ("system", "imagegen"), ("project", "deploy")]
