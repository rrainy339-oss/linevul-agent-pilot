import csv
import hashlib
import json
import re

from fetch import base, src, store

samples = {
    x["sample_id"]: x["code"]
    for x in map(
        json.loads,
        (base.parent / "data/samples.jsonl").read_text(encoding="utf8").splitlines(),
    )
}
# Preserve strings, character literals, raw strings and newlines in comments.
pattern = re.compile(
    r"""R"(?P<sep>[^\s()\\]{0,16})\(.*?\)(?P=sep)"|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|//(?:\\\n|[^\n])*|/\*.*?\*/""",
    re.DOTALL,
)


def clean(s):
    def sub(m):
        t = m.group()
        return " " + "\n" * t.count("\n") if t.startswith(("//", "/*")) else t

    return "\n".join(x.rstrip() for x in pattern.sub(sub, s).splitlines() if x.strip())


def verify(k):
    path = store / (k + ".txt")
    if not path.exists():
        return "missing", ""
    raw = path.read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == json.loads(path.with_suffix(".json").read_text())["sha256"]
    )
    try:
        code = raw.decode("utf8")
    except UnicodeDecodeError:
        code = raw.decode("latin1")
    text = clean(code)
    compact = "".join(text.split())
    target = "".join(clean(src[k]["func_before"]).split())
    if compact.count(target) == 1:
        state = "unique_normalized"
    elif (
        k == "befa462781a16d45"
        and compact.count(target[:405]) == 1
        and compact.count(target[405:]) == 1
        and compact.index(target[405:]) - compact.index(target[:405]) == 539
    ):
        state = "unique_with_5_extra_lines"
    else:
        return "unverified", ""
    if re.search(
        r"(?i)-----BEGIN [A-Z ]*PRIVATE KEY|sk-[a-zA-Z0-9]{16,}|CVE-\d{4}-|CWE-\d+|</?(?:function|source_file)>|External classifier prediction:|ground_truth",
        text,
    ):
        return "review", ""
    return state, text


if __name__ == "__main__":
    from collections import Counter

    rows = []
    for k, target_code in samples.items():
        state, text = verify(k)
        rows.append(
            {
                "sample_id": k,
                "status": state,
                "source_chars": len(text),
                "function_chars": len(target_code),
                "clean_sha256": hashlib.sha256(text.encode()).hexdigest()
                if text
                else "",
            }
        )
    print(Counter(r["status"] for r in rows))
    print(
        [
            (r["sample_id"], r["status"], r["source_chars"])
            for r in rows
            if r in rows[:5] or not r["source_chars"]
        ]
    )
    with (base / "coverage.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
