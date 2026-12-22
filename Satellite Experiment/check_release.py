"""Verify published counts and aggregate errors using only the standard library."""
import csv
from collections import Counter
from pathlib import Path
from statistics import mean
from math import isclose

root = Path(__file__).resolve().parent

def rows(path):
    with (root / path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

samples = rows("Phase 3/samples.csv")
assert len(samples) == len({(x["id"], x["date"], x["sensor"]) for x in samples}) == 3038
assert len({(x["id"], x["date"]) for x in samples}) == 2899
for sensor, counts in [("S1", [992,173,344]), ("S2", [822,200,507])]:
    hist = Counter(x["role"] for x in samples if x["sensor"] == sensor)
    assert [hist[k] for k in ("train","val","eval")] == counts
    scores = [float(x["mae"]) for x in rows("Phase 3/guarded_scores.csv")
              if x["sensor"] == sensor and x["role"] == "eval" and x["method"] == "guarded_ridge"]
    assert len(scores) == 6
    print(sensor, "guarded MAE", round(mean(scores),3))

def key(x):
    return x["flow"], x["lead"], x["delay"]

sites = rows("Phase 4/summary_sites.csv")
summary = rows("Phase 4/summary.csv")
assert len(summary) == len(set(map(key,summary))) == 36
for x in summary:
    group = [v for v in sites if key(v) == key(x)]
    assert len(group) == 3 and len({v["id"] for v in group}) == 3
    for col in ["gauge","timing","updated"]:
        assert isclose(mean(float(v[col]) for v in group), float(x[col]), abs_tol=1e-9)
    assert isclose(1-float(x["updated"])/float(x["gauge"]), float(x["skill"]), abs_tol=1e-9)
print("Verified 3038 samples and all 36 Phase 4 comparisons.")
