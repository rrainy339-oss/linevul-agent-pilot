from common import cases, base, re, random, json, digest

rows = []
for item, fn in cases():
    code = re.sub(r"^(?:cpp|c)\r?\n", "", fn).rstrip()
    # The Tor pair has a return type on a separate line in only one published body.
    if item["project"] == "tor":
        code = code.removeprefix("int\n")
    assert not re.search(
        r"(?i)ground_truth|CVE-\d|CWE-\d|vulnerab|</function>|BEGIN PRIVATE|sk-[A-Za-z0-9]{16}",
        code,
    )
    rows.append(dict(sample_id=item["sample_id"], code=code, sha256=digest(code)))
random.Random(42).shuffle(rows)
p = base / "inputs.jsonl"
text = "".join(json.dumps(x) + "\n" for x in rows)
if p.exists():
    assert p.read_text() == text
else:
    p.write_text(text)
