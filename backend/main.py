"""
Backward-compatible FastAPI entrypoint delegating to `sydrel.server.app`.
Prefer running `sydrel serve` or `uvicorn sydrel.server.app:create_app --factory`.
"""
import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from sydrel.server.app import create_app as _base_create_app  # noqa: E402


def create_app(**kwargs):
    """Create FastAPI app with legacy prediction compatibility routes enabled by default."""
    kwargs.setdefault("enable_legacy_prediction_routes", True)
    return _base_create_app(**kwargs)


__all__ = ["app", "create_app"]


def __getattr__(name: str):
    if name == "app":
        return create_app()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
