#!/usr/bin/env python3
"""Run every ```sql block and claim check in catalog/**/*.md.

A ```sql block fails on an error or no rows. A claim check is an HTML
comment `<!-- claim-check: SELECT ... -->` beside a claim; it fails when it
errors or returns any row, because its rows are the ones that disprove the
claim (git-backed-catalog skill, "Test the documented queries and claims").

The queries read the published URLs. Set QUERY_DATA_DIR to a local build
(for example ../groundsource-work/publish) to run them against local files
before publishing; the public base URL is then rewritten to that directory.
With QUERY_LOCAL_COLLECTIONS (comma-separated ids) as well, only those
collections are read locally and the rest from the bucket: the sync job's
partial rebuilds set it.

Marker before a fence, on its own line:
    <!-- query: no-rows -->   the query may return no rows
Some docs also make claims of the form "this returns 0"; a block whose
first result cell is 0 is accepted only when the prose just before the
fence says "returns 0".

Skips (exit 0) when duckdb is not installed, so the light CI job still runs
the structural gates; the scheduled docs-check workflow installs it.

    python3 tests/test_queries.py
"""
from __future__ import annotations

import os
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = "https://data.source.coop/portolan-mirrors/groundsource/"
FENCE = re.compile(r"```sql\n(.*?)```", re.S)
CLAIM = re.compile(r"<!--\s*claim-check:\s*(.*?)-->", re.S)
PINNED = re.compile(r"/\*\s*pinned:\s*(\d+)\s*\*/")

try:
    import duckdb
except ImportError:
    print("skip  duckdb is not installed")
    raise SystemExit(0)


def blocks():
    for md in sorted((ROOT / "catalog").rglob("*.md")):
        text = md.read_text()
        for m in FENCE.finditer(text):
            before = text[:m.start()].rstrip().splitlines()[-1:] or [""]
            yield md.relative_to(ROOT), m.group(1), before[0]


def claims():
    for md in sorted((ROOT / "catalog").rglob("*.md")):
        for m in CLAIM.finditer(md.read_text()):
            yield md.relative_to(ROOT), m.group(1).strip()


def localise(sql: str, local: str | None, only: set[str] | None) -> str:
    """Point the bucket URLs of a query at QUERY_DATA_DIR. With
    QUERY_LOCAL_COLLECTIONS set, only those collections' URLs move (a partial
    rebuild has only them locally; the rest stay on the bucket, unchanged).
    The path is escaped for a SQL string literal."""
    if not local:
        return sql
    base = str(Path(local).resolve()).replace("'", "''") + "/"
    if only is None:
        return sql.replace(PUBLIC, base)
    for cid in sorted(only):
        sql = sql.replace(f"{PUBLIC}{cid}/", f"{base}{cid}/")
    return sql


def main() -> int:
    local = os.environ.get("QUERY_DATA_DIR")
    only_env = os.environ.get("QUERY_LOCAL_COLLECTIONS")
    only = {c for c in only_env.split(",") if c} if only_env is not None else None
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
    failures = 0
    n = 0
    for path, sql, before in blocks():
        n += 1
        sql = localise(sql, local, only)
        try:
            # DuckDB parses the block itself, so a ';' inside a string or a
            # comment is fine; the result is that of the last statement.
            rows = None
            for stmt in con.extract_statements(sql):
                rows = con.execute(stmt).fetchall()
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL  {path}: {exc}".splitlines()[0])
            failures += 1
            continue
        if not rows and "query: no-rows" not in before:
            print(f"FAIL  {path}: no rows\n{sql}")
            failures += 1
            continue
        zero = "returns 0" in before
        if zero and rows[0][0] != 0:
            print(f"FAIL  {path}: the prose says this returns 0, it returned {rows[0][0]}")
            failures += 1
            continue
        # A single count that comes back 0 is an empty result in disguise.
        if not zero and len(rows) == 1 and len(rows[0]) == 1 and rows[0][0] in (0, None):
            print(f"FAIL  {path}: the single value is {rows[0][0]}; mark it 'returns 0' "
                  "if that is the documented answer")
            failures += 1
            continue
        print(f"ok    {path}: {len(rows)} row(s), first {rows[0] if rows else None}")
    built = json.loads((ROOT / "tools" / "build_report.json").read_text())["record_id"]
    for path, sql in claims():
        n += 1
        # A claim about one Zenodo version ("In record 24553440 ...") carries
        # /* pinned: <record id> */ and is checked only against data built from
        # that record, so a new version does not fail the sync gate on a
        # statement that is still true of the version it names.
        pin = PINNED.search(sql)
        if pin and built != pin.group(1):
            # The sync gate (QUERY_PINNED_SKIP_OK=1) lets the update through;
            # everywhere else, including the weekly docs check, which opens an
            # issue, a stale pinned claim fails until someone re-measures it.
            if os.environ.get("QUERY_PINNED_SKIP_OK") == "1":
                print(f"skip  {path}: claim pinned to {pin.group(1)}, data built from record {built}")
            else:
                print(f"FAIL  {path}: claim pinned to {pin.group(1)} but the data is built from "
                      f"record {built}: re-measure the sentence and its check")
                failures += 1
            continue
        sql = localise(sql, local, only)
        try:
            rows = con.execute(sql).fetchall()
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL  {path}: claim check errors: {exc}".splitlines()[0])
            failures += 1
            continue
        if rows:
            print(f"FAIL  {path}: claim check returned {rows[:3]}\n{sql}")
            failures += 1
            continue
        print(f"ok    {path}: claim holds")
    print(f"{n} queries and claim checks, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
