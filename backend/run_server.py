"""
Legacy server runner delegating to the unified `sydrel.server.app` factory.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn

_SRC = Path(__file__).resolve().parent.parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from backend.main import create_app  # noqa: E402

__all__ = ["create_app"]


if __name__ == "__main__":
    uvicorn.run(
        "backend.main:create_app",
        factory=True,
        host=os.getenv("BACKEND_HOST", "127.0.0.1"),
        port=int(os.getenv("BACKEND_PORT", "8001")),
    )
