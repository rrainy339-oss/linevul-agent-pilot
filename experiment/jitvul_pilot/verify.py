import difflib, re, tarfile, json
from common import base, cases, read, save, digest
from recover import allocated as disk


def compare():
    checks = []
    original = {
        v["commit"]: v for v in json.loads((base / "private/versions.json").read_text())
    }
    inputs = {x["sample_id"]: x for x in read(base / "inputs.jsonl")}
    for item, raw in cases():
        row = original[item["commit"]]
        code = inputs[item["sample_id"]]["code"]
        assert digest(code) == inputs[item["sample_id"]]["sha256"]
        p = base / "snapshots" / (item["commit"] + ".tar.gz")
        if not p.exists() or not row.get("version_ok"):
            checks.append(dict(**item, verified=False))
            continue
        import hashlib

        assert hashlib.sha256(p.read_bytes()).hexdigest() == row["sha256"]
        with tarfile.open(p) as t:
            header = t.next()
            source = t.extractfile(header.name + "/" + item["file"]).read().decode()
            assert t.pax_headers["comment"] == item["commit"]
        # Only these two published signatures; use their unique opening and matching indented closing line.
        signature = code.split("{", 1)[0] + "{"
        matches = source.count(signature)
        if matches != 1:
            checks.append(dict(**item, verified=False, matches=matches))
            continue
        start = source.index(signature)
        lines = source[start:].splitlines()
        closing = code.splitlines()[-1]
        end = next(i for i, l in enumerate(lines) if i and l == closing)
        actual = "\n".join(lines[: end + 1])
        a = code.splitlines()
        b = actual.splitlines()
        ops = [
            (tag, j - i, v - u)
            for tag, i, j, u, v in difflib.SequenceMatcher(
                None, a, b, autojunk=False
            ).get_opcodes()
            if tag != "equal"
        ]
        checks.append(
            dict(
                **item,
                verified=True,
                signature_matches=matches,
                allocated_bytes=disk(p),
                raw_in_source=raw in source,
                language_marker=bool(re.match("^(cpp|c)\n", raw)),
                normalized_equal=code == actual,
                official_lines=len(a),
                snapshot_lines=len(b),
                changed_lines=sum(max(m, n) for _, m, n in ops),
                official_hash=digest(code),
                snapshot_hash=digest(actual),
                label=int(item["side"] == "introducing"),
            )
        )
    save(base / "private/verification.json", checks)
    for x in checks:
        print(
            [
                x.get(k)
                for k in [
                    "project",
                    "side",
                    "verified",
                    "allocated_bytes",
                    "normalized_equal",
                    "official_lines",
                    "snapshot_lines",
                    "changed_lines",
                ]
            ]
        )


if __name__ == "__main__":
    compare()
