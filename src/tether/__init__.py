"""Tether.ai: one place to manage your coding agents' sessions, MCP servers and skills."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("tether-hub")
except PackageNotFoundError:  # running from a source tree that is not installed
    __version__ = "0.0.0+unknown"

__all__ = ["__version__"]
