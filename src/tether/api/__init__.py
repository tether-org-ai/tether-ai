"""HTTP API (FastAPI). `create_app` is the app factory used by `tether serve`."""

from tether.api.app import create_app

__all__ = ["create_app"]
