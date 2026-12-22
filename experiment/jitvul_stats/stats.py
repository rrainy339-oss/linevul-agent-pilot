"""Aggregate statistics for the four frozen pilot archives only."""

import csv, hashlib, json, math, sys, tarfile
from collections import Counter
from pathlib import Path
from statistics import mean

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here / ".deps"))
import tree_sitter_c, tree_sitter_cpp
from tree_sitter import Language, Parser, Query, QueryCursor
from transformers import RobertaTokenizer

pilot = here.parent / "jitvul_pilot"
versions = json.loads((pilot / "private/versions.json").read_text())
tok = RobertaTokenizer.from_pretrained(
    str(here.parents[1] / "assets"), local_files_only=True
)
assert len(tok) == 50265
parsers = {}
for kind, grammar in [("c", tree_sitter_c), ("cpp", tree_sitter_cpp)]:
    lang = Language(grammar.language())
    parsers[kind] = Parser(lang), Query(lang, "(function_definition) @def")


def dump(name, rows):
    with (here / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def distribution(prefix, values):
    v = sorted(values)
    return {
        prefix + "_mean": round(mean(v), 2),
        **{
            prefix + "_p" + str(i): v[math.ceil(len(v) * i / 100) - 1]
            for i in (25, 50, 75, 90, 95, 99, 100)
        },
    }


stats = []
bins = []
diff = []
counts = {}
cache = {}
for r in versions:
    project, side = r["project"], r["side"]
    archive = pilot / "snapshots" / (r["commit"] + ".tar.gz")
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == r["sha256"]
    bodies = Counter()
    lines = []
    tokens = []
    clean = []
    quality = Counter(
        files=0,
        files_with_errors=0,
        definitions_with_errors=0,
        non_utf8=0,
        empty_files=0,
    )
    with tarfile.open(archive) as tar:
        tar.next()
        assert tar.pax_headers["comment"] == r["commit"]
        for entry in tar:
            suffix = Path(entry.name).suffix
            if not entry.isfile() or suffix not in (
                ".c",
                ".cc",
                ".C",
                ".cpp",
                ".cxx",
                ".c++",
                ".h",
                ".hh",
                ".hpp",
                ".hxx",
                ".ipp",
                ".inl",
                ".tpp",
                ".inc",
            ):
                continue
            kind = (
                "c"
                if suffix == ".c" or (suffix in (".h", ".inc") and project == "tor")
                else "cpp"
            )
            parser, query = parsers[kind]
            data = tar.extractfile(entry).read()
            root = parser.parse(data).root_node
            quality["files"] += 1
            quality["files_with_errors"] += root.has_error
            quality["empty_files"] += not data.strip()
            for node in QueryCursor(query).captures(root).get("def", []):
                quality["definitions_with_errors"] += node.has_error
                raw = node.text.replace(b"\r\n", b"\n")
                key = hashlib.sha256(raw).digest()
                bodies[key] += 1
                lines.append(raw.count(b"\n") + 1)
                if key not in cache:
                    s = raw.decode("utf8", "replace")
                    size = len(
                        tok.backend_tokenizer.encode(s, add_special_tokens=False)
                    )
                    if len(cache) % 100 == 0:
                        assert size == len(tok.tokenize(s))
                    cache[key] = (size, "\ufffd" in s)
                size, bad = cache[key]
                quality["non_utf8"] += bad
                tokens.append(size)
                if not node.has_error:
                    clean.append(size)
    n = len(lines)
    assert n == len(tokens) == sum(bodies.values()) and n > 0
    counts[project, side] = bodies
    total = sum(tokens)
    omitted = sum(max(0, t - 510) for t in tokens)
    cut = sum(t > 510 for t in tokens)
    stats.append(
        dict(
            project=project,
            side=side,
            commit=r["commit"],
            **quality,
            definitions=n,
            distinct=len(bodies),
            duplicates=n - len(bodies),
            duplicate_pct=round(100 * (n - len(bodies)) / n, 3),
            **distribution("lines", lines),
            **distribution("tokens", tokens),
            truncated=cut,
            clean_count=len(clean),
            clean_truncated=sum(t > 510 for t in clean),
            clean_truncated_pct=round(
                100 * sum(t > 510 for t in clean) / len(clean), 3
            ),
            truncated_pct=round(100 * cut / n, 3),
            tokens_total=total,
            omitted=omitted,
            omitted_pct=round(100 * omitted / total, 3),
        )
    )
    for unit, values, edges in [
        ("tokens", tokens, [128, 256, 510, 1024, 2048]),
        ("lines", lines, [10, 25, 50, 100, 200]),
    ]:
        low = 0
        for high in [*edges, math.inf]:
            num = sum(low <= x <= high for x in values)
            bins.append(
                dict(
                    project=project,
                    side=side,
                    unit=unit,
                    low=low,
                    high=high,
                    count=num,
                    pct=round(100 * num / n, 3),
                )
            )
            low = high + 1
    print(project, side, n, cut, quality, flush=True)
for project in ("exiv2", "tor"):
    a, b = [counts[project, s] for s in ("introducing", "fixing")]
    same = (a & b).total()
    diff.append(
        dict(
            project=project,
            unchanged=same,
            old_only=a.total() - same,
            new_only=b.total() - same,
            net=b.total() - a.total(),
            multiset_jaccard=round(same / (a | b).total(), 5),
        )
    )
dump("summary.csv", stats)
dump("distribution.csv", bins)
dump("versions.csv", diff)
