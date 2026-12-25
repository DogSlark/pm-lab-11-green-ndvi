"""Compare reproduced numerical results against the previously published CSV."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def main():
    before = (
        pd.read_csv(ROOT / "data/provenance/baseline_district_statistics.csv")
        .set_index("osm_id")
        .sort_index()
    )
    after = pd.read_csv(ROOT / "data/processed/district_statistics.csv").set_index("osm_id").sort_index()
    if not before.index.equals(after.index) or not before["name"].equals(after["name"]):
        raise ValueError("District identity changed")
    deltas = {}
    for column in before.select_dtypes(include="number").columns:
        delta = float(np.max(np.abs(before[column].to_numpy() - after[column].to_numpy())))
        deltas[column] = delta
        if not np.allclose(before[column], after[column], rtol=0, atol=1e-6):
            raise ValueError(f"{column}: changed by {delta}")
    report = {
        "baseline_commit": "19aa6fb282b79b9ed9320ca04659c2a3b788bc96",
        "tolerance_absolute": 1e-6,
        "districts": len(after),
        "passed": True,
        "max_absolute_difference": deltas,
    }
    (ROOT / "data/processed/reproduction_check.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
