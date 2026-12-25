"""Check published artifacts for internal consistency, not human acceptance."""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT):
    root = Path(root)
    results = []

    def require(name, condition):
        results.append({"check": name, "passed": bool(condition)})

    def read(path):
        return (root / path).read_text(encoding="utf-8-sig")

    def rows(path):
        return list(csv.DictReader(read(path).splitlines()))

    plan = json.loads(read("data/processed/plan.json"))
    budget = plan["budget"]
    hours = sum(t["hours"] for t in plan["levelled"])
    require("WBS hours and base budget", hours == plan["hours"] == 108 and budget["base"] == hours * 1000)
    require(
        "Budget reserves",
        budget["risk_reserve"] == budget["base"] * 0.15
        and budget["management_reserve"] == budget["base"] * 0.05
        and budget["total"] == sum(budget[k] for k in ("base", "risk_reserve", "management_reserve")),
    )
    factor = sum(1 / 1.2**year for year in range(1, 4))
    cash = budget["benefit_year"] - budget["support_year"]
    require("NPV", math.isclose(budget["npv"], -budget["base"] + cash * factor))
    require("TCO", budget["tco_3y"] == budget["base"] + 3 * budget["support_year"])
    require(
        "ROI and payback",
        math.isclose(budget["roi"], (3 * budget["benefit_year"] - budget["tco_3y"]) / budget["tco_3y"])
        and math.isclose(budget["payback_years"], budget["base"] / cash),
    )
    require(
        "Break-even benefit",
        math.isclose(budget["break_even_benefit"], budget["support_year"] + budget["base"] / factor),
    )
    for mode in ("cpm", "levelled"):
        tasks = {t["id"]: t for t in plan[mode]}
        consistent = len(tasks) == 12
        for task in tasks.values():
            consistent &= math.isclose(
                task["EF"] - task["ES"], task["hours"] / plan["capacity_hours_per_day"]
            )
            consistent &= all(task["ES"] + 1e-8 >= tasks[p]["EF"] for p in task["predecessors"])
            consistent &= math.isclose(task["LS"] - task["ES"], task["float"], abs_tol=1e-8)
            consistent &= math.isclose(task["LF"] - task["EF"], task["float"], abs_tol=1e-8)
        require(f"{mode}: durations, dependencies, floats", consistent)
    require(
        "CPM and resource durations",
        math.isclose(max(t["EF"] for t in plan["cpm"]), plan["cpm_days"])
        and math.isclose(max(t["EF"] for t in plan["levelled"]), plan["levelled_days"])
        and plan["buffer_end_days"] == plan["levelled_days"] + 7,
    )
    overlap = False
    for owner in {t["owner"] for t in plan["levelled"]}:
        tasks = sorted((t for t in plan["levelled"] if t["owner"] == owner), key=lambda t: t["ES"])
        overlap |= any(a["EF"] > b["ES"] + 1e-8 for a, b in zip(tasks, tasks[1:], strict=False))
    require("No resource overlap after levelling", not overlap)
    schedule = read("docs/schedule.md")
    bars = dict(
        (key, (start, end))
        for key, start, end in re.findall(r":([A-L]), (\d{4}-\d{2}-\d{2}), (\d{4}-\d{2}-\d{2})", schedule)
    )
    require(
        "Gantt agrees with inclusive finish dates",
        len(bars) == 12
        and all(
            bars.get(t["id"])
            == (t["start"], (date.fromisoformat(t["finish"]) + timedelta(days=1)).isoformat())
            for t in plan["levelled"]
        ),
    )
    costs = rows("data/processed/sprint_costs.csv")
    require("Sprint hours and costs", sum(float(r["hours"]) for r in costs) == hours)
    require("Sprint costs equal base", sum(float(r["cost_rub"]) for r in costs) == budget["base"])
    cumulative = 0
    coherent = True
    for row in costs:
        cumulative += float(row["cost_rub"])
        coherent &= cumulative == float(row["cumulative_rub"])
    require("Cumulative sprint budget", coherent)
    utilisation = rows("data/processed/resource_utilisation.csv")
    require(
        "Resource table totals and capacity",
        sum(float(r["hours"]) for r in utilisation if r["mode"] == "levelled") == hours
        and all(float(r["peak_percent"]) <= 100 for r in utilisation if r["mode"] == "levelled"),
    )
    raci = read("docs/stakeholders.md").split("## RACI")[1].split("## Интервью")[0]
    raci_rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in raci.splitlines()
        if line.startswith("|")
    ][2:]
    require(
        "RACI: one A and at least one R per activity",
        len(raci_rows) >= 8
        and all(sum("A" in c.split("/") for c in r[1:]) == 1 for r in raci_rows)
        and all(any("R" in c.split("/") for c in r[1:]) for r in raci_rows),
    )
    original = rows("data/processed/candidate_review_30.csv")
    assisted = rows("data/processed/candidate_assistant_assessment_33.csv")
    require(
        "Original sample: 30 unique points", len(original) == len({r["sample_id"] for r in original}) == 30
    )
    require(
        "Sample strata: 15/15", Counter(r["stratum"] for r in original) == {"center_6km": 15, "outer": 15}
    )
    original_ai = [r for r in assisted if r["sample_kind"] == "original_random_sample"]
    require(
        "AI observations preserve original coordinates and IDs",
        len(original_ai) == 30
        and all(
            all(a[k] == b[k] for k in ("sample_id", "longitude", "latitude", "stratum"))
            for a, b in zip(original, original_ai, strict=True)
        ),
    )
    require(
        "Three supplemental probes kept separate",
        len(assisted) == 33
        and len({r["sample_id"] for r in assisted}) == 33
        and len([r for r in assisted if r["sample_kind"] == "nonrandom_cluster_supplement"]) == 3,
    )
    require(
        "All ten clusters represented",
        {int(r["zone_id_if_top10"]) for r in assisted if r["zone_id_if_top10"]} == set(range(1, 11)),
    )
    require(
        "Point evidence and source dates present",
        all(
            r["evidence_url"].startswith("https://") and r["metadata_url"] and r["imagery_date"]
            for r in assisted
        ),
    )

    second_path = root / "data/reviews/candidate_assistant_assessment_33.csv"
    second_summary = None
    if second_path.exists():
        second = rows("data/reviews/candidate_assistant_assessment_33.csv")
        first_by_id = {r["sample_id"]: r for r in assisted}
        require(
            "Second assessment preserves source rows and observations",
            len(second) == len({r["sample_id"] for r in second}) == len(assisted)
            and all(
                r["sample_id"] in first_by_id
                and all(
                    r.get(k) == v
                    for k, v in first_by_id[r["sample_id"]].items()
                    if not k.startswith("human_")
                )
                for r in second
            ),
        )
        decisions = {"exclude_at_point", "uncertain", "field_check_candidate"}
        require(
            "Second assessment has explicit assessor, date and valid decisions",
            all(
                r.get("second_assessor")
                and r.get("second_review_date")
                and r.get("second_observation")
                and r.get("second_decision") in decisions
                for r in second
            ),
        )
        groups = {}
        for stratum in ("center_6km", "outer"):
            group = [
                r for r in second if r["sample_kind"] == "original_random_sample" and r["stratum"] == stratum
            ]
            counts = Counter(r["second_decision"] for r in group)
            groups[stratum] = {
                "total": len(group),
                "exclude": counts["exclude_at_point"],
                "uncertain": counts["uncertain"],
                "field_check": counts["field_check_candidate"],
            }
        narrative = read("docs/review-52-73.md")
        matches = re.findall(
            r"\|\s*(В радиусе 6 км|Вне радиуса)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|",
            narrative,
        )
        labels = {"В радиусе 6 км": "center_6km", "Вне радиуса": "outer"}
        require(
            "Second assessment narrative agrees with original-sample counts",
            len(matches) == 2
            and all(
                groups[labels[label]]["total"] == 15
                and tuple(map(int, (excluded, uncertain, visit)))
                == tuple(groups[labels[label]][k] for k in ("exclude", "uncertain", "field_check"))
                for label, excluded, uncertain, visit in matches
            ),
        )
        second_summary = {
            "assessors": sorted({r["second_assessor"] for r in second}),
            "groups": groups,
            "supplements_excluded_from_group_rates": True,
            "human_confirmation_rows": dict(Counter(r["human_confirmation"] for r in second)),
        }

    notebooks = [json.loads(p.read_text(encoding="utf-8")) for p in (root / "notebooks").glob("*.ipynb")]
    require(
        "Five notebooks saved without outputs or execution counts",
        len(notebooks) == 5
        and all(
            not c.get("outputs") and c.get("execution_count") is None
            for n in notebooks
            for c in n["cells"]
            if c["cell_type"] == "code"
        ),
    )
    report = {
        "scope": "Internal consistency only; no human review, meeting or sponsor acceptance inferred",
        "passed": all(r["passed"] for r in results),
        "checks": results,
        "human_confirmation_rows": dict(Counter(r["human_confirmation"] for r in assisted)),
        "second_assessment": second_summary,
    }
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = check()
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    raise SystemExit(0 if result["passed"] else 1)
