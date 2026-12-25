"""Repeat QA on another scene; write comparable coverage and district metrics."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import requests
from collect_landsat import collect
from rasterio.features import geometry_mask
from rasterio.warp import Resampling, reproject

ROOT = Path(__file__).resolve().parents[1]
BANDS = ("red", "nir08", "lwir11", "qa_pixel", "qa_radsat")


def compare():
    baseline = json.loads((ROOT / "data/provenance/scene.json").read_text(encoding="utf-8"))
    record = ROOT / "data/provenance/comparison-scene.json"
    if record.exists():
        scene = json.loads(record.read_text(encoding="utf-8"))
    else:
        response = requests.post(
            "https://planetarycomputer.microsoft.com/api/stac/v1/search",
            json={
                "collections": ["landsat-c2-l2"],
                "bbox": [48.85, 55.55, 49.45, 56.0],
                "datetime": "2025-06-01T00:00:00Z/2025-08-31T23:59:59Z",
                "limit": 100,
            },
            timeout=60,
        )
        response.raise_for_status()
        result = response.json()
        if any(x.get("rel") == "next" for x in result.get("links", [])):
            raise RuntimeError("Search is paginated; narrow the period")
        eligible = [
            x
            for x in result["features"]
            if all(b in x.get("assets", {}) for b in BANDS)
            and x["properties"]["datetime"][:10] != baseline["properties"]["datetime"][:10]
            and x["properties"].get("eo:cloud_cover", 100) < 10
            and x["properties"].get("landsat:wrs_path") == baseline["properties"].get("landsat:wrs_path")
            and x["properties"].get("landsat:wrs_row") == baseline["properties"].get("landsat:wrs_row")
        ]
        if not eligible:
            raise ValueError("No second clear summer scene on the same path/row")
        scene = min(eligible, key=lambda x: (x["properties"]["eo:cloud_cover"], x["id"]))
        record.write_text(json.dumps(scene, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Comparison scene", scene["id"], flush=True)
    workspace = ROOT / "data/raw/comparison"
    raw = workspace / "data/raw"
    collect(scene_id=scene["id"], output_dir=raw)
    processed = workspace / "data/processed"
    processed.mkdir(parents=True, exist_ok=True)
    (workspace / "docs/img").mkdir(parents=True, exist_ok=True)
    for name in ("boundary.gpkg", "districts.gpkg"):
        shutil.copyfile(ROOT / "data/processed" / name, processed / name)
    from analyze import analyze

    analyze(workspace)
    table = pd.read_csv(processed / "district_statistics.csv")
    table.to_csv(ROOT / "data/processed/comparison_district_statistics.csv", index=False)
    summary = json.loads((processed / "summary.json").read_text(encoding="utf-8"))
    # Align to the published grid; compare only pixels valid on both dates.
    with rasterio.open(ROOT / "data/processed/ndvi.tif") as src:
        grid, transform, crs = src.shape, src.transform, src.crs
        ndvi1 = src.read(1, masked=True).filled(np.nan)
    with rasterio.open(ROOT / "data/processed/temperature.tif") as src:
        lst1 = src.read(1, masked=True).filled(np.nan)
    aligned = {}
    for name in ("ndvi", "temperature"):
        with rasterio.open(processed / f"{name}.tif") as src:
            dest = np.full(grid, np.nan, dtype="float32")
            reproject(
                src.read(1, masked=True).filled(np.nan),
                dest,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=np.nan,
                dst_transform=transform,
                dst_crs=crs,
                dst_nodata=np.nan,
                resampling=Resampling.nearest,
            )
            aligned[name] = dest
    base = json.loads((ROOT / "data/processed/summary.json").read_text(encoding="utf-8"))
    common = (
        np.isfinite(ndvi1)
        & np.isfinite(lst1)
        & np.isfinite(aligned["ndvi"])
        & np.isfinite(aligned["temperature"])
    )
    priority1 = common & (ndvi1 < 0.3) & (lst1 >= base["threshold_lst_c"])
    priority2 = common & (aligned["ndvi"] < 0.3) & (aligned["temperature"] >= summary["threshold_lst_c"])
    union = int((priority1 | priority2).sum())
    summary["comparison"] = {
        "baseline_scene_id": baseline["id"],
        "common_valid_pixels": int(common.sum()),
        "priority_intersection_pixels": int((priority1 & priority2).sum()),
        "priority_union_pixels": union,
        "priority_jaccard_on_common_support": int((priority1 & priority2).sum()) / union if union else None,
        "method": "Each scene uses its own P75; nearest-neighbour alignment; common valid support only",
    }
    # Separate water from other masked pixels for the baseline, using the exact original grid.
    collect()
    districts = gpd.read_file(ROOT / "data/processed/districts.gpkg")
    city = gpd.read_file(ROOT / "data/processed/boundary.gpkg")
    districts.geometry = districts.geometry.intersection(city.geometry.iloc[0])
    with rasterio.open(ROOT / "data/raw/qa_pixel.tif") as src:
        qa = src.read(1)
        if src.shape != grid or src.crs != crs or src.transform != transform:
            raise ValueError("Baseline QA grid differs from the published outputs")
    inside = geometry_mask(city.to_crs(crs).geometry, grid, transform, invert=True)
    coverage = []
    for _, row in districts.to_crs(crs).iterrows():
        mask = geometry_mask([row.geometry], grid, transform, invert=True) & inside
        water = mask & ((qa.astype("uint16") & (1 << 7)) != 0)
        valid = mask & np.isfinite(ndvi1) & np.isfinite(lst1)
        land = mask & ~water
        coverage.append(
            {
                "name": row["name"],
                "total_pixels": int(mask.sum()),
                "water_pixels": int(water.sum()),
                "nonwater_pixels": int(land.sum()),
                "valid_pixels": int(valid.sum()),
                "valid_fraction_of_nonwater": int(valid.sum()) / int(land.sum()) if land.any() else None,
            }
        )
    pd.DataFrame(coverage).to_csv(ROOT / "data/processed/coverage_breakdown.csv", index=False)
    (ROOT / "data/processed/scene_comparison.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary["comparison"], indent=2), flush=True)


if __name__ == "__main__":
    compare()
