import base64
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

base = Path(__file__).resolve().parent
src = json.loads((base / "sources.json").read_text())
store = base / "files"
store.mkdir(exist_ok=True)


def urls(r):
    f = r["file_name"]
    v = r["project_before"]
    if r["codeLink"].startswith("https://github.com/"):
        repo = r["codeLink"].split("/commit/")[0][19:]
        yield f"https://raw.githubusercontent.com/{repo}/{v}/{f}"
        if r["project"] == "linux":
            yield f"https://kernel.googlesource.com/pub/scm/linux/kernel/git/torvalds/linux/+/{v}/{f}?format=TEXT"
        if r["project"] == "Chrome":
            yield f"https://chromium.googlesource.com/chromium/src/+/{v}/{f}?format=TEXT"
    elif r["project"] == "Android":
        yield v + f + "?format=TEXT"
    else:
        f = v.split("/tree/")[1].split("?")[0]
        h = r["parentID"]
        repo = {
            "xserver": "mirror/xserver",
            "kde": "KDE/kauth",
            "poppler": "tsdgeos/poppler_mirror",
        }[r["project"]]
        yield f"https://raw.githubusercontent.com/{repo}/{h}/{f}"
        yield v.replace("/tree/", "/plain/")


def get(k):
    r = src[k]
    path = store / (k + ".txt")
    if path.exists():
        return
    for url in urls(r):
        try:
            resp = requests.get(url, timeout=24)
            resp.raise_for_status()
            data = resp.content
            if "format=TEXT" in url:
                data = base64.b64decode(data, validate=True)
            if data.lstrip().startswith(b"<") or len(data) < len(r["func_before"]):
                raise ValueError("not source")
            path.write_bytes(data)
            path.with_suffix(".json").write_text(
                json.dumps({"url": url, "sha256": hashlib.sha256(data).hexdigest()})
            )
            print(k, len(data), flush=True)
            return
        except (requests.RequestException, ValueError) as e:
            print(
                k,
                type(e).__name__,
                getattr(getattr(e, "response", None), "status_code", None),
                flush=True,
            )


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(get, list(src)[: int(sys.argv[1])]))
