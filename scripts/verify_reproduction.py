"""Reproduce the published analysis in a separate empty directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify(output_dir):
    work = Path(output_dir).resolve()
    if work == ROOT.resolve() or ROOT.resolve() in work.parents:
        raise ValueError("Choose an output directory outside the source checkout")
    if work.exists() and any(work.iterdir()):
        raise ValueError("Output directory must be empty; existing work is never deleted")
    work.mkdir(parents=True, exist_ok=True)
    for folder in ("scripts", "src"):
        shutil.copytree(ROOT / folder, work / folder, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "data/provenance", work / "data/provenance")
    (work / "data/processed").mkdir(parents=True, exist_ok=True)
    (work / "docs/img").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "data/validation.json", work / "data/validation.json")
    steps = [
        "collect_landsat.py",
        "collect_nominatim.py",
        "analyze.py",
        "validate_data.py",
        "check_reproduction.py",
    ]
    started = time.monotonic()
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    with (work / "reproduction.log").open("w", encoding="utf-8") as log:
        for step in steps:
            print("Running", step, flush=True)
            result = subprocess.run(
                [sys.executable, "-X", "utf8", str(work / "scripts" / step)],
                cwd=work,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            log.flush()
            if result.returncode:
                raise RuntimeError(f"{step} failed; see {work / 'reproduction.log'}")
    report = json.loads((work / "data/processed/reproduction_check.json").read_text(encoding="utf-8"))
    report["execution"] = {
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "python": sys.version.split()[0],
        "inputs": (
            "Landsat downloaded anew; OSM boundaries reconstructed from the pinned provenance snapshots"
        ),
        "raw_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((work / "data/raw").glob("*.tif"))
        },
    }
    (work / "reproduction_verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Attach this report to your own review and state who actually ran the command.")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    verify(args.output_dir)
