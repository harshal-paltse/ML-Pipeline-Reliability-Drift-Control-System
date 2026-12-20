"""Optional FastAPI server package for Sydrel (`pip install sydrel[server]`)."""

from sydrel.server.app import create_app

__all__ = ["app", "create_app"]


def __getattr__(name: str):
    if name == "app":
        from sydrel.server import app as app_mod

        return app_mod.app
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
