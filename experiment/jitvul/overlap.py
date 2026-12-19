"""Compare against existing Big-Vul test split only; never infer train exclusion."""

import csv, json, re
from validate import base, load, select, parts, write, digest


def norm(f):
    return digest("".join(f.split()))


rows = load()
chosen = select(rows)
csv.field_size_limit(64000000)
tests = set()
cves = set()
fix = set()
with (base.parents[1] / "assets/test.csv").open(encoding="utf-8-sig", newline="") as f:
    for r in csv.DictReader(f):
        for name in ("processed_func", "func_before", "func_after"):
            if r[name].strip():
                tests.add(norm(r[name]))
        cves.update(re.findall(r"CVE-\d+-\d+", r["CVE ID"].upper()))
        fix.add(r["commit_id"].strip().lower())


def count(cohort):
    return dict(
        n=len(cohort),
        matched_cve_rows=sum(r["cve"].upper() in cves for r in cohort),
        matched_fix_rows=sum(
            r["vulnerability_fixing_commit_id"].lower() in fix for r in cohort
        ),
        matched_function_rows=sum(
            any(norm(fn) in tests for fn in parts(r)) for r in cohort
        ),
    )


result = dict(
    train_overlap="unknown",
    reference="Big-Vul test only",
    release=count(rows),
    pilot=count([rows[i] for i in chosen]),
)
write(base / "overlap.json", result)
print(result)
