"""Download real Landsat windows; never store expiring SAS credentials."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import rasterio
import requests
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

ROOT = Path(__file__).resolve().parents[1]
BBOX = (48.85, 55.55, 49.45, 56.0)


def collect(refresh=False, scene_id=None, output_dir=None):
    pinned = json.loads((ROOT / "data/provenance/scene.json").read_text(encoding="utf-8"))
    wanted = scene_id or pinned["id"]
    raw = Path(output_dir) if output_dir else ROOT / "data/raw"
    if wanted != pinned["id"] and raw.resolve() == (ROOT / "data/raw").resolve():
        raise ValueError("A different scene requires a separate --output-dir; the main cache is protected")
    raw.mkdir(parents=True, exist_ok=True)
    bands = ["red", "nir08", "lwir11", "qa_pixel", "qa_radsat"]
    if not refresh and (raw / "scene.json").exists() and all((raw / f"{b}.tif").exists() for b in bands):
        cached = json.loads((raw / "scene.json").read_text(encoding="utf-8"))
        if cached["id"] != wanted:
            raise ValueError("Cache contains a different scene; choose another output directory")
        print("Using cached scene", cached["id"])
        return cached["id"]
    if wanted == pinned["id"]:
        scene = pinned
    else:
        response = requests.get(
            "https://planetarycomputer.microsoft.com/api/stac/v1/collections/landsat-c2-l2/items/" + wanted,
            timeout=60,
        )
        response.raise_for_status()
        scene = response.json()
    if not all(band in scene.get("assets", {}) for band in bands):
        raise ValueError("Scene lacks required SR/ST/QA assets")
    # A missing marker makes interrupted downloads visibly incomplete.
    (raw / "scene.json").unlink(missing_ok=True)
    print(scene["id"], flush=True)
    for band in ["red", "nir08", "lwir11", "qa_pixel", "qa_radsat"]:
        url = scene["assets"][band]["href"]
        signed = requests.get(
            "https://planetarycomputer.microsoft.com/api/sas/v1/sign", params={"href": url}, timeout=60
        )
        signed.raise_for_status()
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".TIF"):
            with rasterio.open(signed.json()["href"]) as src:
                bounds = transform_bounds("EPSG:4326", src.crs, *BBOX, densify_pts=21)
                window = from_bounds(*bounds, src.transform).round_offsets().round_lengths()
                values = src.read(1, window=window, boundless=True, fill_value=0)
                profile = src.profile.copy()
                profile.update(
                    height=values.shape[0],
                    width=values.shape[1],
                    transform=src.window_transform(window),
                    compress="deflate",
                )
                with rasterio.open(raw / f"{band}.tif", "w", **profile) as dst:
                    dst.write(values, 1)
        print(band, values.shape, flush=True)
    (raw / "scene.json").write_text(json.dumps(scene, ensure_ascii=False, indent=2), encoding="utf-8")
    return scene["id"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene-id", help="Default: exact scene pinned in provenance/scene.json")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    collect(args.refresh, args.scene_id, args.output_dir)
