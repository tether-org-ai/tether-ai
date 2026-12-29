"""Settings (SDD section 14).

Precedence, highest first: values passed in code (CLI flags), TETHER_*
environment variables (nested with "__", e.g. TETHER_SERVER__PORT), the
config.toml in the data folder, then defaults.
"""

import ipaddress
import os
import re
from pathlib import Path
from typing import Annotated, Any, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import (
    BaseSettings,
    NoDecode,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


def default_home() -> Path:
    """The data folder: $TETHER_HOME, or ~/.tether."""
    return Path(os.environ.get("TETHER_HOME") or Path.home() / ".tether").expanduser()


class HomeMap(NamedTuple):
    """The host's home folder and where it is mounted in a container (TETHER_HOME_MAP="/home/me=/host-home").

    Agent folders are read on the container side; the paths the app shows are translated to the host side, so they
    mean something to the person reading them and resume commands work on the host. Paths recorded by the agents
    themselves (a session's working folder) are host paths already and are never translated.
    """

    host: Path
    container: Path

    @classmethod
    def parse(cls, value: str) -> "HomeMap":
        host, sep, container = value.partition("=")
        if not sep or not Path(host).is_absolute() or not Path(container).is_absolute():
            raise ValueError(f"TETHER_HOME_MAP must be HOST=CONTAINER with two absolute paths, not {value!r}")
        return cls(Path(host), Path(container))

    def to_host(self, path: Path) -> Path:
        """A container path under the mounted home, as the host sees it; any other path unchanged."""
        return _moved(path, self.container, self.host)

    def text_to_host(self, text: str) -> str:
        """Every container path under the mounted home inside a command line, as the host sees it."""
        container = re.escape(str(self.container))
        return re.sub(rf"(?<![\w/.-]){container}(?![\w.-])", lambda _: str(self.host), text)

    def to_container(self, path: Path) -> Path:
        """A host path under the home, as the container sees it; any other path unchanged."""
        return _moved(path, self.host, self.container)


def _moved(path: Path, source: Path, target: Path) -> Path:
    try:
        return target / path.relative_to(source)
    except ValueError:
        return path


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ServerSettings(Section):
    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)
    open_browser: bool = True
    allowed_hosts: list[str] = Field(default_factory=list)
    trusted_proxies: list[str] = Field(default_factory=list)

    @field_validator("trusted_proxies")
    @classmethod
    def _addresses_or_networks(cls, value: list[str]) -> list[str]:
        for entry in value:
            try:
                ipaddress.ip_network(entry, strict=False)
            except ValueError as exc:
                raise ValueError(f"{entry!r} is not an IP address or network (e.g. 10.0.0.5 or 172.18.0.0/16)") from exc
        return value


class AuthSettings(Section):
    idle_timeout_hours: int = Field(default=12, ge=1)
    session_max_days: int = Field(default=30, ge=1)


class ProfileSetting(Section):
    agent: str
    path: Path
    label: str | None = None
    """Ignored: a profile is titled with its account's name. Kept so that a config file written by an earlier version
    still loads."""


class AdapterSetting(Section):
    enabled: bool = True


class IndexSettings(Section):
    tool_output_max_chars: int = Field(default=4000, ge=0)
    exclude_projects: list[str] = Field(default_factory=list)


class SafetySettings(Section):
    retention_days: int = Field(default=30, ge=1)
    retention_gb: float = Field(default=2, gt=0)
    live_window_seconds: int = Field(default=10, ge=0)


class HandoffSettings(Section):
    """The optional summary of a session by a model (FR-SES-12). Off until `summariser` is "model"; the rules need none
    of this."""

    summariser: Literal["rules", "model"] = "rules"
    provider: Literal["anthropic", "openai-compatible"] = "anthropic"
    model: str = ""
    """Empty: the default model for Anthropic. An OpenAI-compatible URL has no default."""
    api_key_env: str = ""
    """The name of the environment variable that holds the key, never the key. Empty: ANTHROPIC_API_KEY for Anthropic,
    and no key for an OpenAI-compatible URL, so that a key never goes to a server it is not for."""
    base_url: str = ""
    max_input_chars: int = Field(default=300_000, ge=2_000)
    """The most text sent in one request. Lower it for a model with a small context window."""
    timeout_seconds: int = Field(default=180, ge=1)


class SharingSettings(Section):
    display_name: str = ""
    project_roots: list[Path] = Field(default_factory=list)
    max_package_mb: int = Field(default=500, ge=1)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TETHER_", env_nested_delimiter="__", extra="ignore")

    home: Path = Field(default_factory=default_home)
    """Tether.ai's own data folder (TETHER_HOME)."""
    dev_home: Path | None = None
    """Read agent folders under this home instead of the real one (TETHER_DEV_HOME, used by the dev stack)."""
    home_map: Annotated[HomeMap | None, NoDecode] = None
    """The host home and its container mount (TETHER_HOME_MAP="/home/me=/host-home"), set by the Docker image."""
    log_level: LogLevel = "INFO"
    admin_username: str | None = None
    admin_password_file: Path | None = None
    """With admin_username, creates the admin at start-up from a file holding the password (TETHER_ADMIN_USERNAME and
    TETHER_ADMIN_PASSWORD_FILE). The password itself is never taken from a variable or a flag."""
    read_only: bool = False
    """Refuse every plan and apply route (`tether serve --read-only`, TETHER_READ_ONLY)."""
    enable_writes: bool = True
    """Changing agent files is on since release 0.2.0; TETHER_ENABLE_WRITES=0 switches it off. --read-only is stricter:
    it refuses to share a session too."""
    server: ServerSettings = Field(default_factory=ServerSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    profiles: list[ProfileSetting] = Field(default_factory=list)
    adapters: dict[str, AdapterSetting] = Field(default_factory=dict)
    index: IndexSettings = Field(default_factory=IndexSettings)
    safety: SafetySettings = Field(default_factory=SafetySettings)
    sharing: SharingSettings = Field(default_factory=SharingSettings)
    handoff: HandoffSettings = Field(default_factory=HandoffSettings)

    @field_validator("home_map", mode="before")
    @classmethod
    def _parse_home_map(cls, value: Any) -> Any:
        if isinstance(value, str):
            return HomeMap.parse(value) if value else None
        return value

    def extra_profiles(self) -> dict[str, list[Path]]:
        """The folders under [[profiles]], by agent. `~` is the home the agents are read from, and a host path is turned
        into the path the container sees."""
        found: dict[str, list[Path]] = {}
        for entry in self.profiles:
            path = entry.path
            if path.parts[:1] == ("~",):
                path = self.agents_home.joinpath(*path.parts[1:])
            elif self.home_map:
                path = self.home_map.to_container(path)
            found.setdefault(entry.agent, []).append(path)
        return found

    def shown(self, path: str | Path) -> str:
        """A path the app read, as the user should see it: host-side when running in a container."""
        return str(self.home_map.to_host(Path(path))) if self.home_map else str(path)

    def shown_text(self, text: str) -> str:
        """A command line the app built, with its paths as the user should see them."""
        return self.home_map.text_to_host(text) if self.home_map else text

    @property
    def config_file(self) -> Path:
        return self.home / "config.toml"

    @property
    def agents_home(self) -> Path:
        """Where the agents' folders are looked up: the dev home, else the container side of the home map, else the
        user's home."""
        if self.dev_home:
            return self.dev_home.expanduser()
        if self.home_map:
            return self.home_map.container
        return Path.home()

    @property
    def agents_home_set(self) -> bool:
        """True when the agents home is not simply the user's home, so the adapters must be told where to look."""
        return self.dev_home is not None or self.home_map is not None

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        toml = TomlConfigSettingsSource(settings_cls, toml_file=default_home() / "config.toml")
        return (init_settings, env_settings, toml)


def load_settings(**overrides: Any) -> Settings:
    """Settings from every source; keyword arguments (CLI flags) win. None values are ignored."""
    return Settings(**{k: v for k, v in overrides.items() if v is not None})
