import importlib.util
import json
from pathlib import Path

import pytest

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
        (raw / f"{band}.tif").touch()
    monkeypatch.setattr(collection.requests, "get", lambda *a, **k: pytest.fail("Unexpected network request"))


def test_default_uses_pinned_cache_without_catalog_search(tmp_path, monkeypatch):
    make_cache(tmp_path, monkeypatch, "PINNED")
    assert collection.collect() == "PINNED"


def test_wrong_cache_is_not_silently_accepted(tmp_path, monkeypatch):
    make_cache(tmp_path, monkeypatch, "OTHER")
    with pytest.raises(ValueError, match="different scene"):
        collection.collect()
