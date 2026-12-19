"""Expected values come from the committed analysis snapshot, so the tests never hard-code a number that can drift."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def results() -> dict:
    return json.loads((REPORTS / "results.json").read_text())


def snapshot(name: str) -> pd.DataFrame:
    return pd.read_csv(REPORTS / "snapshot" / f"{name}.csv")


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"
