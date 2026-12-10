from __future__ import annotations

import csv
import os
from datetime import date, timedelta
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parents[1]
MODEL = os.environ.get("C2C_MODEL", "claude-opus-5-5")
FY_START, FY_END = date(2025, 1, 1), date(2025, 12, 31)
SNAPSHOT = date(2026, 2, 15)
FY_MONTHS = [date(2025, m, 1) for m in range(1, 13)]
BETAS = ["server-side-fallback-2026-07-01"]


def client() -> anthropic.Anthropic:
    env = ROOT / ".env"
    if env.exists() and not os.environ.get("ANTHROPIC_API_KEY"):
        for line in env.read_text().splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                os.environ["ANTHROPIC_API_KEY"] = line.split("=", 1)[1].strip()
    return anthropic.Anthropic()


def read_csv(path: Path) -> list[dict]:
    with path.open() as f:
        return list(csv.DictReader(f))


def d(s: str) -> date:
    return date.fromisoformat(s)


def add_months(x: date, n: int) -> date:
    y, m = divmod(x.month - 1 + n, 12)
    return date(x.year + y, m + 1, 1)


def month_end(x: date) -> date:
    return add_months(date(x.year, x.month, 1), 1) - timedelta(days=1)


def money(x: float) -> float:
    return round(x + 1e-9, 2)


def long_date(x: date) -> str:
    return x.strftime("%B %-d, %Y")
