#!/usr/bin/env python3
"""Gates for the sync's decisions, with Zenodo replaced by fixtures.
No network; nothing in the repository is written.

    python3 tests/test_sync.py
"""
from __future__ import annotations

import contextlib
import copy
import io
import datetime as dt
import email.utils
import urllib.error
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import sync  # noqa: E402

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


state = json.loads((ROOT / "tools" / "upstream.json").read_text())


def record(**over) -> dict:
    """A Zenodo API answer shaped like /records/<id>/versions/latest."""
    rec = {
        "id": int(state["record_id"]), "conceptrecid": state["concept_recid"],
        "doi": state["doi"],
        "metadata": {"title": state["title"], "publication_date": state["publication_date"],
                     "license": {"id": "cc-by-4.0"},
                     "creators": [{"name": n} for n in state["creators"]],
                     "description": state["description_html"],
                     "relations": {"version": [{"index": state["version_index"]}]}},
        "links": {"self_html": state["record_url"]},
        "files": [{"key": state["file"]["key"], "size": state["file"]["size"],
                   "checksum": "md5:" + state["file"]["md5"],
                   "links": {"self": state["file"]["url"]}}],
    }
    for k, v in over.items():
        rec[k] = v
    return rec


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def run(rec: dict, *flags: str) -> tuple[int, str]:
    with tempfile.TemporaryDirectory() as tmp:
        st = Path(tmp) / "upstream.json"
        st.write_text(json.dumps(state))
        out = io.StringIO()
        argv = ["sync.py", *flags, "--work", tmp]
        code = 0
        with mock.patch.object(sync, "UPSTREAM", st), \
                mock.patch.object(sync, "request", lambda url: Answer(json.dumps(rec).encode())), \
                mock.patch.object(sys, "argv", argv), \
                mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}), \
                contextlib.redirect_stdout(out):
            try:
                code = sync.main()
            except SystemExit as exc:
                code = exc.code
        expect(json.loads(st.read_text()) == state, f"{flags}: a probe or dry run wrote the state")
        return code, out.getvalue()


def changed(text: str) -> str | None:
    lines = [ln for ln in text.splitlines() if ln.startswith("changed=")]
    return lines[-1].split("=", 1)[1] if lines else None


code, out = run(record(), "--probe-only")
expect(code == 0 and changed(out) == "false", f"unchanged record: {code} {changed(out)}")

new = record(id=int(state["record_id"]) + 1)
code, out = run(new, "--probe-only")
expect(code == 0 and changed(out) == "probe", "a new record id must trigger the rebuild job")

md5 = copy.deepcopy(record())
md5["files"][0]["checksum"] = "md5:" + "0" * 32
code, out = run(md5, "--probe-only")
expect(changed(out) == "probe", "a new md5 on the same record must trigger the rebuild job")

code, out = run(new, "--dry-run")
expect(code == 0 and "would download" in out, "dry run must report the rebuild and stop")

code, out = run(record(), "--probe-only", "--force")
expect(changed(out) == "probe", "--force must trigger the rebuild job")

lic = record()
lic["metadata"]["license"] = {"id": "cc-by-nc-4.0"}
code, out = run(lic, "--probe-only")
expect(code == 2 and changed(out) is None, "a licence change must stop for review")

two = record()
two["files"].append({"key": "extra.csv", "size": 1, "checksum": "md5:0", "links": {"self": "x"}})
code, _out = run(two, "--probe-only")
expect(code == 2, "a second file must stop for review")

sha = record()
sha["files"][0]["checksum"] = "sha256:" + "0" * 64
code, _out = run(sha, "--probe-only")
expect(code == 2, "a non-md5 checksum must stop for review")

# A rebuild that fails part-way must leave tools/upstream.json as it was, so the
# next probe still reports the new version; a schema refusal (exit 2) stays 2.
for child_code, want in ((1, 1), (2, 2)):
    with tempfile.TemporaryDirectory() as tmp:
        st = Path(tmp) / "upstream.json"
        st.write_text(json.dumps(state))
        failing = mock.Mock(return_value=mock.Mock(returncode=child_code))
        argv = ["sync.py", "--work", tmp]
        with mock.patch.object(sync, "UPSTREAM", st), \
                mock.patch.object(sync, "request", lambda url: Answer(json.dumps(new).encode())), \
                mock.patch.object(sync, "download", lambda seen, work: None), \
                mock.patch.object(sync.subprocess, "run", failing), \
                mock.patch.object(sys, "argv", argv), \
                mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}), \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                code = sync.main()
            except SystemExit as exc:
                code = exc.code
        expect(code == want, f"a build exiting {child_code} must exit {want}, got {code}")
        expect(json.loads(st.read_text()) == state, "a failed rebuild must restore the state")
        with mock.patch.object(sync, "UPSTREAM", st), \
                mock.patch.object(sync, "request", lambda url: Answer(json.dumps(new).encode())), \
                mock.patch.object(sys, "argv", ["sync.py", "--probe-only"]), \
                mock.patch.dict("os.environ", {"GITHUB_OUTPUT": ""}), \
                contextlib.redirect_stdout(out := io.StringIO()):
            sync.main()
        expect(changed(out.getvalue()) == "probe", "after a failed rebuild the version is pending")

# Retry-After: delta-seconds, HTTP-date, junk, and a wait past the cap.
expect(sync.retry_after("120", 30) == 120, "Retry-After seconds")
expect(sync.retry_after("not a date", 30) == 30, "unparseable Retry-After falls back")
expect(sync.retry_after(None, 30) == 30, "no Retry-After uses the backoff")
expect(0 < sync.retry_after(email.utils.format_datetime(
    dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=90), usegmt=True), 30) <= 91,
    "Retry-After HTTP-date")
slow = urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "3600"}, None)
sleeps = mock.Mock()
with mock.patch.object(sync.urllib.request, "urlopen", mock.Mock(side_effect=slow)), \
        mock.patch.object(sync.time, "sleep", sleeps), \
        contextlib.redirect_stdout(io.StringIO()):
    try:
        sync.request("https://zenodo.org/x")
        raised = False
    except urllib.error.HTTPError:
        raised = True
expect(raised and not sleeps.called, "a Retry-After past the cap stops without retrying early")

expect(sync.same({"record_id": state["record_id"], "file": {"md5": state["file"]["md5"]}},
                 state), "the recorded state must equal itself")

if failures:
    raise SystemExit(1)
print("sync gates passed")
