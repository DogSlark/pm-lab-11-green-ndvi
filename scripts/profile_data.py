"""Profile all required vector layers and raster inputs/outputs."""

import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio

ROOT = Path(__file__).resolve().parents[1]


def profile():
    report = {
        "scope": "Full file extents; city-mask coverage is reported separately",
        "vectors": {},
        "rasters": {},
    }
    for path in sorted((ROOT / "data/processed").glob("*.gpkg")):
        frame = gpd.read_file(path)
        fields = {}
        for column in frame.columns.drop("geometry"):
            values = frame[column]
            fields[column] = {
                "dtype": str(values.dtype),
                "nulls": int(values.isna().sum()),
                "distinct": int(values.nunique(dropna=True)),
            }
        report["vectors"][path.name] = {
            "rows": len(frame),
            "crs": str(frame.crs),
            "bounds": frame.total_bounds.tolist(),
            "null_geometry": int(frame.geometry.isna().sum()),
            "empty_geometry": int(frame.geometry.is_empty.sum()),
            "invalid_geometry": int((~frame.geometry.is_valid).sum()),
            "duplicate_geometry": int(frame.geometry.duplicated().sum()),
            "fields": fields,
        }
    for relative in ("data/raw", "data/processed"):
        for path in sorted((ROOT / relative).glob("*.tif")):
            with rasterio.open(path) as src:
                values = src.read(1, masked=True)
                valid = values.compressed()
                finite = valid[np.isfinite(valid)]
                report["rasters"][str(path.relative_to(ROOT)).replace("\\", "/")] = {
                    "shape": list(src.shape),
                    "dtype": src.dtypes[0],
                    "crs": str(src.crs),
                    "transform": list(src.transform),
                    "nodata": src.nodata,
                    "total": int(values.size),
                    "masked": int(np.ma.getmaskarray(values).sum()),
                    "finite": int(finite.size),
                    "minimum": float(finite.min()) if finite.size else None,
                    "maximum": float(finite.max()) if finite.size else None,
                    "mean": float(finite.mean()) if finite.size else None,
                }
    (ROOT / "data/processed/data_profile.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({name: row["rows"] for name, row in report["vectors"].items()}, ensure_ascii=False))
    print("Profiled", len(report["rasters"]), "rasters")
    return report


if __name__ == "__main__":
    profile()
