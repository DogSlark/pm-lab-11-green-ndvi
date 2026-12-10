"""Prepare 30 reproducible candidate points; human land-use decisions remain empty."""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import transform

ROOT = Path(__file__).resolve().parents[1]


def prepare():
    output = ROOT / "data/processed/candidate_review_30.csv"
    if output.exists():
        existing = pd.read_csv(output, dtype=str, keep_default_na=False)
        reviewed = existing["review_status"].ne("pending").any()
        human_fields = [
            "land_use",
            "suitable_for_field_assessment",
            "evidence_url",
            "imagery_date",
            "reviewer",
            "review_date",
            "comment",
        ]
        edited = existing.reindex(columns=human_fields, fill_value="").ne("").any().any()
        if reviewed or edited:
            raise ValueError("Refusing to overwrite human review; preserve it in a separate version")
    with rasterio.open(ROOT / "data/processed/ndvi.tif") as src:
        vegetation = src.read(1, masked=True).filled(np.nan)
        grid, crs = src.transform, src.crs
    with rasterio.open(ROOT / "data/processed/temperature.tif") as src:
        temperature = src.read(1, masked=True).filled(np.nan)
    summary = json.loads((ROOT / "data/processed/summary.json").read_text(encoding="utf-8"))
    rows, cols = np.where(
        np.isfinite(vegetation)
        & (vegetation < 0.3)
        & np.isfinite(temperature)
        & (temperature >= summary["threshold_lst_c"])
    )
    xs, ys = rasterio.transform.xy(grid, rows, cols)
    center = gpd.GeoSeries.from_xy([49.12], [55.79], crs=4326).to_crs(crs).iloc[0]
    distance = np.hypot(np.array(xs) - center.x, np.array(ys) - center.y)
    rng = np.random.default_rng(20261210)
    result = []
    for stratum, mask in [("center_6km", distance <= 6000), ("outer", distance > 6000)]:
        pool = np.flatnonzero(mask)
        if len(pool) < 15:
            raise ValueError(f"Too few candidate pixels in {stratum}")
        chosen = rng.choice(pool, size=15, replace=False)
        lon, lat = transform(crs, "EPSG:4326", np.array(xs)[chosen], np.array(ys)[chosen])
        for k, x, y in zip(chosen, lon, lat, strict=True):
            result.append(
                {
                    "sample_id": len(result) + 1,
                    "stratum": stratum,
                    "longitude": x,
                    "latitude": y,
                    "ndvi": vegetation[rows[k], cols[k]],
                    "lst_c": temperature[rows[k], cols[k]],
                    "scene_id": summary["scene_id"],
                    "review_status": "pending",
                    "land_use": "",
                    "suitable_for_field_assessment": "",
                    "evidence_url": "",
                    "imagery_date": "",
                    "reviewer": "",
                    "review_date": "",
                    "comment": "",
                }
            )
    pd.DataFrame(result).to_csv(output, index=False)
    print("Prepared 30 distinct candidate pixels, 15 per stratum; none reviewed")


if __name__ == "__main__":
    prepare()
