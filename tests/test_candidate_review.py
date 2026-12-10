import importlib.util
from pathlib import Path

import pandas as pd
import pytest

spec = importlib.util.spec_from_file_location(
    "review", Path(__file__).parents[1] / "scripts/prepare_candidate_review.py"
)
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)


@pytest.mark.parametrize(
    "row",
    [
        {"review_status": "reviewed", "reviewer": "analyst"},
        {"review_status": "pending", "reviewer": "", "land_use": "roof"},
    ],
)
def test_sampling_never_overwrites_a_human_review(tmp_path, monkeypatch, row):
    monkeypatch.setattr(review, "ROOT", tmp_path)
    output = tmp_path / "data/processed/candidate_review_30.csv"
    output.parent.mkdir(parents=True)
    pd.DataFrame([row]).to_csv(output, index=False)
    before = output.read_bytes()
    with pytest.raises(ValueError, match="overwrite human review"):
        review.prepare()
    assert output.read_bytes() == before
