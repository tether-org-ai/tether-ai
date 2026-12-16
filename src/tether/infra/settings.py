"""Settings (SDD section 14).

Precedence, highest first: values passed in code (CLI flags), TETHER_*
environment variables (nested with "__", e.g. TETHER_SERVER__PORT), the
config.toml in the data folder, then defaults.
"""

import ipaddress
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


def default_home() -> Path:
    """The data folder: $TETHER_HOME, or ~/.tether."""
    return Path(os.environ.get("TETHER_HOME") or Path.home() / ".tether").expanduser()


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


class AdapterSetting(Section):
    enabled: bool = True


class IndexSettings(Section):
    tool_output_max_chars: int = Field(default=4000, ge=0)
    exclude_projects: list[str] = Field(default_factory=list)


class SafetySettings(Section):
    retention_days: int = Field(default=30, ge=1)
    retention_gb: float = Field(default=2, gt=0)
    live_window_seconds: int = Field(default=10, ge=0)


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
    log_level: LogLevel = "INFO"
    admin_username: str | None = None
    admin_password_file: Path | None = None
    """With admin_username, creates the admin at start-up from a file holding the password (TETHER_ADMIN_USERNAME and
    TETHER_ADMIN_PASSWORD_FILE). The password itself is never taken from a variable or a flag."""
    read_only: bool = False
    """Refuse every plan and apply route (`tether serve --read-only`, TETHER_READ_ONLY)."""
    server: ServerSettings = Field(default_factory=ServerSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    profiles: list[ProfileSetting] = Field(default_factory=list)
    labels: dict[str, str] = Field(default_factory=dict)
    """Names the user gave to profiles, by profile id (`[labels]`). They win over a label found anywhere else."""
    adapters: dict[str, AdapterSetting] = Field(default_factory=dict)
    index: IndexSettings = Field(default_factory=IndexSettings)
    safety: SafetySettings = Field(default_factory=SafetySettings)
    sharing: SharingSettings = Field(default_factory=SharingSettings)

    @property
    def config_file(self) -> Path:
        return self.home / "config.toml"

    @property
    def agents_home(self) -> Path:
        """Where the agents' folders are looked up: the dev home if set, else the user's home."""
        return (self.dev_home or Path.home()).expanduser()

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
