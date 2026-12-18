"""Statistics from EkaCare NidaanKosha-100k (CC BY-SA 4.0) used to build data/lab_tests.csv.

NidaanKosha rows are (test_name, value, unit, loinc, ...) extracted from Indian lab reports by an LLM, so
its LOINC codes are only a grouping key here; they are verified by hand in step 3 before any use.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

REPO = "ekacare/NidaanKosha-100k-V1.0"
SHARDS = ("data/train-00000-of-00002.parquet", "data/train-00001-of-00002.parquet")
OUT_DIR = Path("data/raw/nidaankosha")


def fetch_shards(out_dir: Path = OUT_DIR) -> list[Path]:
    from dotenv import load_dotenv
    from huggingface_hub import hf_hub_download

    load_dotenv(Path(".env"))
    return [Path(hf_hub_download(REPO, s, repo_type="dataset", local_dir=str(out_dir),
                                 token=os.environ.get("HF_TOKEN"))) for s in SHARDS]


def lab_test_stats(parquet_paths: list[Path], top_n: int = 40) -> list[dict]:
    """Per LOINC: row count, 5 most common names, majority unit and its share, p05/p50/p95 of numeric values
    in that unit. Non-numeric values are ignored."""
    df = pd.concat([pd.read_parquet(p, columns=["test_name", "value", "unit", "loinc"]) for p in parquet_paths])
    df = df[df["loinc"].notna() & (df["loinc"] != "None")]
    df["unit"] = df["unit"].fillna("").replace("None", "")
    df["num"] = pd.to_numeric(df["value"], errors="coerce")
    out = []
    for loinc, g in df.groupby("loinc"):
        units = g["unit"].value_counts()
        top_unit = units.index[0]
        vals = g.loc[(g["unit"] == top_unit) & g["num"].notna(), "num"]
        out.append({
            "loinc": loinc, "rows": len(g), "top_names": list(g["test_name"].value_counts().index[:5]),
            "top_unit": top_unit, "unit_share": round(units.iloc[0] / len(g), 3),
            "p05": float(vals.quantile(0.05)) if len(vals) else None,
            "p50": float(vals.quantile(0.50)) if len(vals) else None,
            "p95": float(vals.quantile(0.95)) if len(vals) else None,
        })
    out.sort(key=lambda s: -s["rows"])
    return out[:top_n]


def main() -> None:
    paths = fetch_shards()
    stats = lab_test_stats(paths, top_n=80)
    df = pd.DataFrame(stats)
    df["top_names"] = df["top_names"].map(" | ".join)
    df.to_csv(OUT_DIR / "lab_test_stats.csv", index=False)
    print(df.to_string(max_colwidth=70))


if __name__ == "__main__":
    main()
