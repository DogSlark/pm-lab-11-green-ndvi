import csv
import importlib.util
import io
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
        "data/reviews/candidate_assistant_assessment_33.csv",
        "docs/review-52-73.md",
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


def test_rejects_repeated_point_in_second_assessment(artifact_copy):
    path = artifact_copy / "data/reviews/candidate_assistant_assessment_33.csv"
    content = path.read_text(encoding="utf-8").replace(
        "\n1,original_random_sample,", "\n2,original_random_sample,", 1
    )
    path.write_text(content, encoding="utf-8")
    report = submission.check(artifact_copy)
    failed = [r["check"] for r in report["checks"] if not r["passed"]]
    assert "Second assessment preserves source rows and observations" in failed


def test_rejects_second_assessment_summary_that_disagrees_with_csv(artifact_copy):
    path = artifact_copy / "docs/review-52-73.md"
    content = path.read_text(encoding="utf-8").replace(
        "| Вне радиуса | 10 | 5 | 0 |", "| Вне радиуса | 10 | 4 | 1 |"
    )
    path.write_text(content, encoding="utf-8")
    report = submission.check(artifact_copy)
    failed = [r["check"] for r in report["checks"] if not r["passed"]]
    assert failed == ["Second assessment narrative agrees with original-sample counts"]


def test_accepts_human_confirmation_without_changing_ai_observations(artifact_copy):
    path = artifact_copy / "data/reviews/candidate_assistant_assessment_33.csv"
    reader = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8")))
    fieldnames = reader.fieldnames
    records = list(reader)
    for record in records:
        record.update(
            human_confirmation="pending",
            human_reviewer="",
            human_review_date="",
            human_comment="",
        )
    records[0].update(
        human_confirmation="confirmed",
        human_reviewer="synthetic-reviewer",
        human_review_date="2026-12-25",
        human_comment="synthetic-test",
    )
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)
    report = submission.check(artifact_copy)
    assert report["passed"]
    assert report["second_assessment"]["human_confirmation_rows"]["confirmed"] == 1
