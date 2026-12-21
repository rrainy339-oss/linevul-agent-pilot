"""Download only the four public revision archives. Never extract or execute source."""

import os, time, tarfile, shutil, json, hashlib, ctypes, requests
from common import cases, base, save, read, append

folder = base / "snapshots"
log = base / "download.jsonl"


def allocated(p):
    if os.name != "nt":
        return p.stat().st_blocks * 512
    import msvcrt

    data = ctypes.create_string_buffer(24)
    with p.open("rb") as f:
        h = ctypes.c_void_p(msvcrt.get_osfhandle(f.fileno()))
        if not ctypes.windll.kernel32.GetFileInformationByHandleEx(
            h, 1, data, len(data)
        ):
            raise ctypes.WinError()
    return int.from_bytes(data.raw[:8], "little")


def check(p, item, body):
    with tarfile.open(p, "r:gz") as tar:
        first = tar.next()
        prefix = first.name.split("/")[0]
        actual = tar.pax_headers.get("comment", "")
        file = tar.getmember(prefix + "/" + item["file"])
        assert file.isfile()
        source = tar.extractfile(file).read().decode("utf-8")
        match = source.count(body)
        norm = "".join(source.split()).count("".join(body.split()))
        files = [f for f in tar.getmembers() if f.isfile()]
        return dict(
            actual_commit=actual,
            version_ok=actual == item["commit"] and prefix.endswith(item["commit"]),
            file_found=True,
            exact_occurrences=match,
            normalized_occurrences=norm,
            files=len(files),
            uncompressed_bytes=sum(f.size for f in files),
            archive_bytes=p.stat().st_size,
            allocated_bytes=allocated(p),
            sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
        )


def main():
    folder.mkdir(exist_ok=True)
    results = []
    for item, body in cases():
        path = folder / (item["commit"] + ".tar.gz")
        url = (
            "https://codeload.github.com/" + item["repo"] + "/tar.gz/" + item["commit"]
        )
        row = dict(**item, url=url)
        try:
            if not path.exists():
                free = shutil.disk_usage(folder).free
                if free < 2 * 1024**3:
                    raise RuntimeError("Insufficient disk space")
                part = path.with_suffix(".part")
                transfer = dict(
                    commit=item["commit"], free_before=free, bytes=0, complete=False
                )
                t = time.perf_counter()
                try:
                    with requests.get(
                        url,
                        stream=True,
                        timeout=(15, 100),
                        headers={"Accept-Encoding": "identity"},
                    ) as resp:
                        transfer["http"] = resp.status_code
                        resp.raise_for_status()
                        with part.open("wb") as f:
                            for chunk in resp.iter_content(262144):
                                transfer["bytes"] += len(chunk)
                                if transfer["bytes"] > free - 1024**3:
                                    raise RuntimeError("Disk reserve")
                                f.write(chunk)
                    part.rename(path)
                    transfer["complete"] = True
                finally:
                    transfer["seconds"] = time.perf_counter() - t
                    append(log, transfer)
            row.update(check(path, item, body))
            row["status"] = (
                "ok"
                if row["version_ok"] and row["exact_occurrences"] == 1
                else "review"
            )
        except Exception as e:
            row.update(status="error", error=str(e))
        print(row, flush=True)
        results.append(row)
        save(base / "private/versions.json", results)


if __name__ == "__main__":
    main()
