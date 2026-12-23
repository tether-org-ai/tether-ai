"""The skills that come with Codex: those of its plugins, and its built-in ones."""

from pathlib import Path

from tests.adapters.claude.test_plugin_skills import skill
from tests.adapters.codex.test_plugin_servers import plugin
from tether.adapters.codex.adapter import Adapter


def test_the_skills_of_plugins_that_are_on_and_the_built_in_ones_are_listed(isolated_home: Path) -> None:
    folder = skill(plugin(isolated_home, "pdf", "s") / "skills" / "pdf", "pdf")
    skill(plugin(isolated_home, "off", "s") / "skills" / "hidden", "hidden")
    skill(isolated_home / ".codex" / "skills" / "mine", "mine")
    skill(isolated_home / ".codex" / "skills" / ".system" / "imagegen", "imagegen")
    (isolated_home / ".codex" / "config.toml").write_text(
        '[plugins."pdf@market"]\nenabled = true\n[plugins."off@market"]\nenabled = false\n'
    )
    adapter = Adapter(home=isolated_home, env={})

    skills = {s.name: s for s in adapter.list_skills(adapter.detect()[0])}

    assert {n: s.scope for n, s in skills.items()} == {"mine": "global", "imagegen": "system", "pdf:pdf": "plugin"}
    assert (skills["pdf:pdf"].plugin, skills["pdf:pdf"].path) == ("pdf", folder)
    assert skills["pdf:pdf"].place == isolated_home / ".codex" / "plugins" / "cache"
