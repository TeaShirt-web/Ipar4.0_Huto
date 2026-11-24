"""A config/beallitasok.json betöltése.

A "_leiras" kezdetű kulcsok csak magyarázatok, betöltéskor kimaradnak.
"""
from __future__ import annotations

import json
from pathlib import Path

ALAP_UT = Path(__file__).resolve().parents[2] / "config" / "beallitasok.json"


def _tisztit(d):
    if isinstance(d, dict):
        return {k: _tisztit(v) for k, v in d.items() if not k.startswith("_")}
    return d


def betolt(ut: str | Path | None = None) -> dict:
    """Beolvassa a beállításokat (alapból a repó config/beallitasok.json fájlját)."""
    ut = Path(ut) if ut else ALAP_UT
    with open(ut, encoding="utf-8") as f:
        return _tisztit(json.load(f))
