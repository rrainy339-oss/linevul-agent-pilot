"""Export function_definition nodes from the four local C/C++ snapshots."""
import csv
import hashlib
import json
import sys
import tarfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / ".deps"))
import tree_sitter_c
import tree_sitter_cpp
from tree_sitter import Language, Parser, Query, QueryCursor

PILOT = HERE.parent / "jitvul_pilot"
OUT = HERE / "functions"
EXT = set(".c .cc .C .cpp .cxx .c++ .h .hh .hpp .hxx .ipp .inl .tpp .inc".split())
PARSERS = {}
for kind, grammar in [("c", tree_sitter_c), ("cpp", tree_sitter_cpp)]:
    lang = Language(grammar.language())
    PARSERS[kind] = Parser(lang), Query(lang, "(function_definition) @def")


def name_of(node):
    d = node.child_by_field_name("declarator")
    while d:
        if d.type in ("identifier", "field_identifier", "qualified_identifier",
                      "destructor_name", "operator_name", "template_function",
                      "template_method", "type_identifier"):
            return d.text.decode()
        if d.type == "operator_cast":
            return d.text.decode().split("(")[0].strip()
        if d.type in ("parenthesized_declarator", "reference_declarator"):
            d = next((n for n in d.named_children if n.type != "comment"), None)
        else:
            d = d.child_by_field_name("declarator")
    return None


def export(v, expected, index, files):
    project, commit = v["project"], v["commit"]
    archive = PILOT / "snapshots" / (commit + ".tar.gz")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != v["sha256"]:
        raise ValueError(archive)
    counts = Counter()
    dest = OUT / f"{project}_{v['side']}.jsonl"
    with tarfile.open(archive) as tar, dest.open("w", encoding="utf8") as out:
        prefix = tar.next().name + "/"
        if tar.pax_headers["comment"] != commit:
            raise ValueError(commit)
        for entry in tar:
            ext = Path(entry.name).suffix
            if not entry.isfile() or ext not in EXT:
                continue
            kind = "c" if ext == ".c" or (project == "tor" and ext in (".h", ".inc")) else "cpp"
            parser, query = PARSERS[kind]
            data = tar.extractfile(entry).read()
            root = parser.parse(data).root_node
            nodes = QueryCursor(query).captures(root).get("def", [])
            path = entry.name.removeprefix(prefix)
            common = [project, v["side"], commit, path, kind]
            files.writerow(common + [root.has_error, len(nodes)])
            counts["files"] += 1
            counts["files_with_errors"] += root.has_error
            for n in sorted(nodes, key=lambda x: (x.start_byte, x.end_byte)):
                counts["definitions"] += 1
                counts["definitions_with_errors"] += n.has_error
                name = name_of(n)
                counts["unnamed"] += name is None
                row = common + [counts["definitions"], name, n.start_point.row + 1,
                                n.end_point.row + 1, n.start_byte, n.end_byte,
                                n.has_error, hashlib.sha256(n.text).hexdigest()]
                index.writerow(row)
                obj = dict(zip(FIELDS, row))
                obj["source"] = n.text.decode("utf8")
                out.write(json.dumps(obj, ensure_ascii=False) + "\n")
    print(dest.name, counts, flush=True)
    for key in ("files", "files_with_errors", "definitions", "definitions_with_errors"):
        if counts[key] != int(expected[key]):
            raise ValueError((commit, key, counts[key], expected[key]))


FIELDS = "project side commit path language record name start_line end_line start_byte end_byte has_error sha256".split()
if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with (HERE / "summary.csv").open(encoding="utf-8-sig") as f:
        baseline = {r["commit"]: r for r in csv.DictReader(f)}
    with (OUT / "index.csv").open("w", encoding="utf-8-sig", newline="") as a, (
        OUT / "files.csv"
    ).open("w", encoding="utf-8-sig", newline="") as b:
        index, files = csv.writer(a), csv.writer(b)
        index.writerow(FIELDS)
        files.writerow(FIELDS[:5] + ["file_has_error", "definitions"])
        for v in json.loads((PILOT / "private/versions.json").read_text()):
            export(v, baseline[v["commit"]], index, files)

