"""Generate sprint spending and utilisation from the saved plan."""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def allocation(task, start, end):
    return max(0.0, min(task["EF"], end) - max(task["ES"], start)) * 1.2


def main():
    plan = json.loads((ROOT / "data/processed/plan.json").read_text(encoding="utf-8"))
    rows, total = [], 0.0
    utilisation = []
    for sprint in range(1, 6):
        a, b = 10 * (sprint - 1), 10 * sprint
        hours = sum(allocation(t, a, b) for t in plan["levelled"])
        total += hours
        rows.append(
            {
                "sprint": sprint,
                "hours": round(hours, 6),
                "cost_rub": round(hours * 1000, 2),
                "cumulative_rub": round(total * 1000, 2),
            }
        )
        for mode in ("cpm", "levelled"):
            for owner in ("Юрий", "Айбулат", "Марис"):
                tasks = [t for t in plan[mode] if t["owner"] == owner]
                person_hours = sum(allocation(t, a, b) for t in tasks)
                cuts = sorted({a, b, *(max(a, min(b, x)) for t in tasks for x in (t["ES"], t["EF"]))})
                peak = max(
                    (
                        sum(t["ES"] < (x + y) / 2 < t["EF"] for t in tasks)
                        for x, y in zip(cuts[:-1], cuts[1:], strict=True)
                        if y - x > 1e-8
                    ),
                    default=0,
                )
                utilisation.append(
                    {
                        "mode": mode,
                        "sprint": sprint,
                        "owner": owner,
                        "hours": round(person_hours, 6),
                        "capacity_hours": 12,
                        "average_percent": round(person_hours / 12 * 100, 2),
                        "peak_percent": peak * 100,
                    }
                )
    if abs(total - plan["hours"]) > 1e-6:
        raise ValueError("Sprint intervals do not cover the whole plan")
    pd.DataFrame(rows).to_csv(ROOT / "data/processed/sprint_costs.csv", index=False)
    pd.DataFrame(utilisation).to_csv(ROOT / "data/processed/resource_utilisation.csv", index=False)
    print(json.dumps(rows, ensure_ascii=False))
    print("Resource utilisation table generated; estimates, not actual hours")


if __name__ == "__main__":
    main()
