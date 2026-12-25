#!/usr/bin/env python3
"""Keep the mirror in step with the Groundsource record on Zenodo.

    python3 tools/sync.py --probe-only            # one API request: is there a new version?
    python3 tools/sync.py --work DIR [--dry-run]  # probe, then download, build, regenerate
    python3 tools/sync.py --work DIR --force      # rebuild the current version anyway

The probe is a single GET of the concept record's latest version
(``/api/records/18647053/versions/latest``). It compares the record id and the
parquet file's md5 with ``tools/upstream.json``. When both match, the run
stops: ``changed=false``. Almost every week it ends there.

When they differ (or with ``--force``) the run downloads the one parquet file
serially, checks Zenodo's size and md5, rebuilds with ``tools/build_data.py``,
re-renders the thumbnail when a chiitiler server answers, and regenerates the
metadata with ``tools/make_catalog.py``. It does not upload: the workflow (or the
maintainer) runs ``tools/upload_data.py --confirm --force --data-dir DIR/publish``
and then ``tools/publish.py --confirm``, and commits ``catalog/`` and ``tools/*.json``.

Exit 2 means a change that needs a person: the licence is no longer CC BY 4.0,
the record no longer holds exactly one parquet file, or the file's columns or
location types changed (tools/build_data.py exits 2 for those). A failed
rebuild restores ``tools/upstream.json``, so the next run tries again. Zenodo rate limits: the client
sends a generic User-Agent, backs off on 429 and 403 honouring Retry-After,
and gives up after four tries rather than retrying harder.

Outputs for GitHub Actions go to $GITHUB_OUTPUT: ``changed`` is ``false``,
``probe`` (probe-only run that saw a change) or ``true`` (rebuilt).
"""
from __future__ import annotations

import argparse
import datetime as dt
import email.utils
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
TRIES = 4


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace(
        "+00:00", "Z")


def output(**kv: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    for k, v in kv.items():
        print(f"{k}={v}")
        if path:
            with open(path, "a") as f:
                f.write(f"{k}={v}\n")


MAX_WAIT = 600


def retry_after(value: str | None, default: int) -> int:
    """Seconds from a Retry-After header (delta-seconds or HTTP-date), else default."""
    if not value:
        return default
    value = value.strip()
    if value.isdigit():
        return int(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return default
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return max(0, math.ceil((when - dt.datetime.now(dt.timezone.utc)).total_seconds()))


def request(url: str):
    """urlopen with a generic User-Agent and a polite backoff on 429/403/5xx."""
    delay = 30
    for attempt in range(1, TRIES + 1):
        req = urllib.request.Request(url, headers={"User-Agent": gs.USER_AGENT,
                                                   "Accept": "application/json"})
        try:
            return urllib.request.urlopen(req, timeout=600)
        except urllib.error.HTTPError as exc:
            if exc.code not in (403, 429, 500, 502, 503, 504) or attempt == TRIES:
                raise
            wait = retry_after(exc.headers.get("Retry-After"), delay)
            if wait > MAX_WAIT:
                # Never come back sooner than Zenodo asked; give up instead.
                print(f"  HTTP {exc.code}: Zenodo asks for {wait}s; stopping", flush=True)
                raise
            print(f"  HTTP {exc.code} from Zenodo; waiting {wait}s (try {attempt}/{TRIES})",
                  flush=True)
            time.sleep(wait)
            delay *= 2
    raise AssertionError("unreachable")


def probe() -> dict:
    """The latest version of the concept record, reduced to what the mirror records."""
    with request(f"{gs.ZENODO_API}/{gs.CONCEPT_RECID}/versions/latest") as r:
        rec = json.load(r)
    m = rec["metadata"]
    files = [f for f in rec["files"] if f["key"].endswith(gs.FILE_KEY_HINT)]
    lic = (m.get("license") or {}).get("id")
    problems = []
    if lic != "cc-by-4.0":
        problems.append(f"licence is {lic!r}, not cc-by-4.0")
    if len(files) != 1 or len(rec["files"]) != 1:
        problems.append(f"record holds {[f['key'] for f in rec['files']]}, not one parquet file")
    if problems:
        print("needs review: " + "; ".join(problems))
        raise SystemExit(2)
    f = files[0]
    algo, _, digest = f["checksum"].partition(":")
    if algo != "md5":
        print(f"needs review: checksum is {algo}, not md5")
        raise SystemExit(2)
    return {
        "record_id": str(rec["id"]),
        "concept_recid": str(rec.get("conceptrecid") or gs.CONCEPT_RECID),
        "doi": rec["doi"],
        "title": m["title"],
        "publication_date": m["publication_date"],
        "version_index": (m.get("relations", {}).get("version") or [{}])[0].get("index"),
        "license": lic,
        "creators": [c["name"] for c in m["creators"]],
        "description_html": m.get("description", ""),
        "record_url": rec["links"]["self_html"],
        "file": {"key": f["key"], "size": f["size"], "md5": digest,
                 "url": f["links"]["self"]},
    }


def same(seen: dict, have: dict) -> bool:
    return (seen["record_id"] == have.get("record_id")
            and seen["file"]["md5"] == have.get("file", {}).get("md5"))


def download(seen: dict, work: Path) -> Path:
    f = seen["file"]
    dest = work / "upstream" / f["key"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == f["size"] and md5(dest) == f["md5"]:
        print(f"  {dest} already matches Zenodo's md5")
        return dest
    tmp = dest.with_suffix(".part")
    print(f"  downloading {f['url']} ({f['size']:,} bytes)", flush=True)
    with request(f["url"]) as r, tmp.open("wb") as out:
        shutil.copyfileobj(r, out, 1 << 20)
    if tmp.stat().st_size != f["size"] or md5(tmp) != f["md5"]:
        raise SystemExit("download does not match Zenodo's size and md5")
    tmp.replace(dest)
    return dest


def md5(path: Path) -> str:
    h = hashlib.md5()  # noqa: S324 - Zenodo publishes md5
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def chiitiler_up(port: int) -> bool:
    try:
        urllib.request.urlopen(f"http://localhost:{port}/health", timeout=5).read()
        return True
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description="Sync the mirror with Zenodo.")
    ap.add_argument("--work", type=Path)
    ap.add_argument("--probe-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--chiitiler-port", type=int, default=13671)
    a = ap.parse_args()

    have = json.loads(UPSTREAM.read_text()) if UPSTREAM.exists() else {}
    seen = probe()
    changed = not same(seen, have)
    print(f"Zenodo latest: record {seen['record_id']} ({seen['publication_date']}), "
          f"{seen['file']['key']} md5 {seen['file']['md5']}")
    print(f"mirror built:  record {have.get('record_id')} md5 {have.get('file', {}).get('md5')}")
    if not changed and not a.force:
        print("no new version")
        output(changed="false")
        return 0
    if a.probe_only:
        print("new version" if changed else "no new version; --force asks for a rebuild")
        output(changed="probe")
        return 0
    if a.work is None:
        ap.error("--work is required to rebuild")
    if a.dry_run:
        print("dry run: would download, rebuild and regenerate")
        output(changed="false")
        return 0

    work = a.work.resolve()
    download(seen, work)
    previous = UPSTREAM.read_text() if UPSTREAM.exists() else None
    try:
        return rebuild(seen, have, work, a.chiitiler_port)
    except BaseException:
        # Restore the last built state, so a rerun after the fix sees the new
        # version as still pending instead of "no new version".
        if previous is None:
            UPSTREAM.unlink(missing_ok=True)
        else:
            UPSTREAM.write_text(previous)
        raise


def step(cmd: list[str]) -> None:
    """Run a tool; its exit code becomes ours (2 = needs review, else failure)."""
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print(f"{Path(cmd[1]).name} exited {r.returncode}")
        raise SystemExit(2 if r.returncode == 2 else 1)


def rebuild(seen: dict, have: dict, work: Path, port: int) -> int:
    # build_data.py reads the candidate record. For the same file, the previous
    # row count is known and the build must reproduce it; a new file has none.
    record = {**seen, "checked": now(), "synced": now()}
    same_file = seen["file"]["md5"] == have.get("file", {}).get("md5")
    record["file"]["rows"] = have.get("file", {}).get("rows") if same_file else None
    UPSTREAM.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    py = sys.executable
    step([py, str(ROOT / "tools/build_data.py"), "--work", str(work)])
    rows = json.loads((ROOT / "tools/build_report.json").read_text())["rows"]
    record["file"]["rows"] = rows
    UPSTREAM.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
    data = work / "publish"
    step([py, str(ROOT / "tools/make_catalog.py"), "--data-dir", str(data)])
    if chiitiler_up(port):
        r = subprocess.run([py, str(ROOT / "tools/thumbnail.py"), "--data-dir", str(data),
                            "--port", str(port)])
        if r.returncode == 0:
            step([py, str(ROOT / "tools/make_catalog.py"), "--data-dir", str(data)])
        else:
            print("::warning::thumbnail render failed; the previous image stays")
    else:
        print("::warning::no chiitiler; the previous thumbnail stays")
    output(changed="true")
    print(f"rebuilt. Next: tools/upload_data.py --confirm --force --data-dir {data}, "
          "then tools/publish.py --confirm, then commit catalog/ and tools/*.json")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
