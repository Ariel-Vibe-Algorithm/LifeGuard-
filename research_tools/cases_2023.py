"""Extract police case counts for 2023 into research/datasets/crime_cases_2023.csv.

The main raw file (research/datasets/crime_by_stat_area_summary.csv) covers 2024-2025 only and is the
input of the graded notebook, so it is left untouched. 2023 is added as a separate input file.

Steps (from the repo root):
    1. python -m research_tools.israel_layer build --years 2023 2024 2025 --skip-lights --skip-accidents
       WARNING: this also overwrites research/datasets/crime_by_stat_area_summary.csv with a 3-year version.
       Restore it right after:  git checkout -- research/datasets/crime_by_stat_area_summary.csv
    2. python -m research_tools.cases_2023

Step 2 checks that the 3-year build gives exactly the same 2024 and 2025 counts as the tracked raw file,
for every unit, so the 2023 column comes from the same pipeline (same case de-duplication, same codes).
"""
from __future__ import annotations

import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DERIVED = os.path.join(ROOT, "research", "samples", "israel", "derived", "crime_units_all_2023-2024-2025.csv")
RAW = os.path.join(ROOT, "research", "datasets", "crime_by_stat_area_summary.csv")
OUT = os.path.join(ROOT, "research", "datasets", "crime_cases_2023.csv")


def read(path: str) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    if not os.path.exists(DERIVED):
        print(f"missing {DERIVED} - run step 1 (see docstring)")
        return 1
    raw = read(RAW)
    if "cases_2023" in raw[0]:
        print("the raw file has a cases_2023 column: it was overwritten by the build. "
              "Run: git checkout -- research/datasets/crime_by_stat_area_summary.csv")
        return 1
    built = {r["unit"]: r for r in read(DERIVED)}
    out, problems = [], []
    for r in raw:
        b = built.get(r["unit"])
        if b is None:
            problems.append(f"{r['unit']}: not in the 3-year build")
            continue
        for y in ("2024", "2025"):
            if int(float(b[f"cases_{y}"])) != int(float(r[f"cases_{y}"])):
                problems.append(f"{r['unit']}: cases_{y} {b[f'cases_{y}']} != {r[f'cases_{y}']}")
        out.append({"unit": r["unit"], "cases_2023": int(float(b["cases_2023"]))})
    if problems:
        print(f"{len(problems)} mismatches, nothing written:")
        print("\n".join(problems[:20]))
        return 1
    with open(OUT, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["unit", "cases_2023"])
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} units, 2024/2025 counts identical to the raw file -> {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
