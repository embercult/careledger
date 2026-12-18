"""Reference data: the synthetic lab_test table (data/lab_tests.csv) and dataset fetchers."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

LAB_TESTS_CSV = Path(__file__).resolve().parents[2] / "data" / "lab_tests.csv"


@dataclass(frozen=True)
class LabTest:
    key: str
    display_name: str
    loinc: str
    loinc_verified: bool
    loinc_name: str
    unit: str
    decimals: int
    ref_low: float | None
    ref_high: float | None
    sample_low: float
    sample_high: float
    plausible_low: float | None
    plausible_high: float | None
    aliases: tuple[str, ...]


def _num(s: str) -> float | None:
    return float(s) if s.strip() else None


def load_lab_tests(path: Path = LAB_TESTS_CSV) -> list[LabTest]:
    with path.open(encoding="utf-8", newline="") as f:
        return [LabTest(key=r["key"], display_name=r["display_name"], loinc=r["loinc"],
                        loinc_verified=r["loinc_verified"].strip().lower() == "true",
                        loinc_name=r.get("loinc_name", ""), unit=r["unit"],
                        decimals=int(r["decimals"]), ref_low=_num(r["ref_low"]), ref_high=_num(r["ref_high"]),
                        sample_low=float(r["sample_low"]), sample_high=float(r["sample_high"]),
                        plausible_low=_num(r.get("plausible_low", "")), plausible_high=_num(r.get("plausible_high", "")),
                        aliases=tuple(a for a in r["aliases"].split("|") if a))
                for r in csv.DictReader(f)]
