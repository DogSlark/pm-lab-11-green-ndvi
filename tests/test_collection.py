import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from rasterio.transform import from_origin

spec = importlib.util.spec_from_file_location(
    "collection", Path(__file__).parents[1] / "scripts/collect_landsat.py"
)
collection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collection)


def make_cache(tmp_path, monkeypatch, cached_id):
    monkeypatch.setattr(collection, "ROOT", tmp_path)
    provenance = tmp_path / "data/provenance"
    provenance.mkdir(parents=True)
    (provenance / "scene.json").write_text(json.dumps({"id": "PINNED"}))
    raw = tmp_path / "data/raw"
    raw.mkdir()
    (raw / "scene.json").write_text(json.dumps({"id": cached_id}))
    for band in ["red", "nir08", "lwir11", "qa_pixel", "qa_radsat"]:
        (raw / f"{band}.tif").write_bytes(("original-" + band).encode())
    monkeypatch.setattr(collection.requests, "get", lambda *a, **k: pytest.fail("Unexpected network request"))


def test_default_uses_pinned_cache_without_catalog_search(tmp_path, monkeypatch):
    make_cache(tmp_path, monkeypatch, "PINNED")
    assert collection.collect() == "PINNED"


def test_wrong_cache_is_not_silently_accepted(tmp_path, monkeypatch):
    make_cache(tmp_path, monkeypatch, "OTHER")
    with pytest.raises(ValueError, match="different scene"):
        collection.collect()


@pytest.mark.parametrize("refresh", [False, True])
@pytest.mark.parametrize("destination", ["default", "relative_alias", "absolute_alias"])
def test_foreign_scene_cannot_modify_primary_cache(tmp_path, monkeypatch, refresh, destination):
    make_cache(tmp_path, monkeypatch, "PINNED")
    monkeypatch.chdir(tmp_path)
    raw = tmp_path / "data/raw"
    before = {p.name: p.read_bytes() for p in raw.iterdir()}
    output = {
        "default": None,
        "relative_alias": Path("data/raw/../raw"),
        "absolute_alias": raw / ".." / "raw",
    }[destination]
    with pytest.raises(ValueError, match="separate --output-dir"):
        collection.collect(refresh=refresh, scene_id="OTHER", output_dir=output)
    assert {p.name: p.read_bytes() for p in raw.iterdir()} == before


@pytest.mark.parametrize("refresh", [False, True])
def test_foreign_scene_downloads_to_separate_directory(tmp_path, monkeypatch, refresh):
    make_cache(tmp_path, monkeypatch, "PINNED")
    primary = tmp_path / "data/raw"
    before = {p.name: p.read_bytes() for p in primary.iterdir()}
    monkeypatch.setattr(collection, "BBOX", (0, 0, 2, 2))
    bands = ["red", "nir08", "lwir11", "qa_pixel", "qa_radsat"]
    inputs = tmp_path / "source"
    inputs.mkdir()
    for i, band in enumerate(bands):
        with collection.rasterio.open(
            inputs / f"{band}.tif",
            "w",
            driver="GTiff",
            width=2,
            height=2,
            count=1,
            dtype="uint16",
            crs="EPSG:4326",
            transform=from_origin(0, 2, 1, 1),
        ) as dst:
            dst.write(np.full((2, 2), 100 + i, dtype="uint16"), 1)
    item = {"id": "OTHER", "assets": {b: {"href": b} for b in bands}}

    def get(url, params=None, timeout=None):
        value = item if "/items/OTHER" in url else {"href": str(inputs / f"{params['href']}.tif")}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: value)

    monkeypatch.setattr(collection.requests, "get", get)
    output = tmp_path / "separate"
    assert collection.collect(refresh=refresh, scene_id="OTHER", output_dir=output) == "OTHER"
    assert json.loads((output / "scene.json").read_text())["id"] == "OTHER"
    for i, band in enumerate(bands):
        with collection.rasterio.open(output / f"{band}.tif") as src:
            np.testing.assert_array_equal(src.read(1), np.full((2, 2), 100 + i))
    assert {p.name: p.read_bytes() for p in primary.iterdir()} == before
