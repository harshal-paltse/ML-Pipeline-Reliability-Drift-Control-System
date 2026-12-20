"""Safe dataset & profile I/O utilities (Parquet, CSV, JSON)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load_dataframe(path: str | Path) -> pd.DataFrame:
    """Load a tabular dataset from Parquet, CSV, or JSON/JSONL."""
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise FileNotFoundError(f"Dataset file not found: {p}")

    ext = p.suffix.lower()
    if ext == ".parquet":
        return pd.read_parquet(p)
    if ext == ".csv":
        return pd.read_csv(p)
    if ext in (".json", ".jsonl"):
        return pd.read_json(p, lines=(ext == ".jsonl"))
    raise ValueError(
        f"Unsupported dataset format '{ext}'. Expected .parquet, .csv, .json, or .jsonl."
    )
