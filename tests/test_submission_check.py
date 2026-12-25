import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("submission", ROOT / "scripts/check_submission.py")
submission = importlib.util.module_from_spec(spec)
spec.loader.exec_module(submission)


@pytest.fixture
def artifact_copy(tmp_path):
    files = [
        "data/processed/plan.json",
        "data/processed/sprint_costs.csv",
        "data/processed/resource_utilisation.csv",
        "data/processed/candidate_review_30.csv",
        "data/processed/candidate_assistant_assessment_33.csv",
        "docs/schedule.md",
        "docs/stakeholders.md",
    ]
    files += [str(p.relative_to(ROOT)) for p in (ROOT / "notebooks").glob("*.ipynb")]
    for name in files:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    return tmp_path


def test_rejects_gantt_date_that_differs_from_resource_plan(artifact_copy):
    assert submission.check(artifact_copy)["passed"]
    path = artifact_copy / "docs/schedule.md"
    content = path.read_text(encoding="utf-8").replace(
        ":B, 2026-12-01, 2026-12-11", ":B, 2026-12-02, 2026-12-11"
    )
    path.write_text(content, encoding="utf-8")
    report = submission.check(artifact_copy)
    failed = [r["check"] for r in report["checks"] if not r["passed"]]
    assert failed == ["Gantt agrees with inclusive finish dates"]


def test_rejects_two_accountable_roles_for_one_activity(artifact_copy):
    path = artifact_copy / "docs/stakeholders.md"
    content = path.read_text(encoding="utf-8").replace(
        "| Устав проекта | A/R | C | I | C |", "| Устав проекта | A/R | A | I | C |"
    )
    path.write_text(content, encoding="utf-8")
    report = submission.check(artifact_copy)
    failed = [r["check"] for r in report["checks"] if not r["passed"]]
    assert failed == ["RACI: one A and at least one R per activity"]
