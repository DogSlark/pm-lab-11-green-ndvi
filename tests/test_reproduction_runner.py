import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "verify_reproduction", Path(__file__).parents[1] / "scripts/verify_reproduction.py"
)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


@pytest.mark.parametrize("child", [False, True])
def test_verification_cannot_write_into_source_checkout(tmp_path, monkeypatch, child):
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(runner, "ROOT", source)
    destination = source / "generated" if child else source
    with pytest.raises(ValueError, match="outside the source"):
        runner.verify(destination)
    assert list(source.iterdir()) == []


def test_verification_preserves_nonempty_destination(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(runner, "ROOT", source)
    destination = tmp_path / "existing"
    destination.mkdir()
    marker = destination / "important.txt"
    marker.write_text("existing work", encoding="utf-8")
    with pytest.raises(ValueError, match="must be empty"):
        runner.verify(destination)
    assert marker.read_text(encoding="utf-8") == "existing work"
    assert list(destination.iterdir()) == [marker]
