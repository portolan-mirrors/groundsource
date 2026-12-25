#!/usr/bin/env python3
"""Unit gates for the build's fixed choices. No network, no data files.

    python3 tests/test_build.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_data  # noqa: E402
import gs  # noqa: E402
import make_catalog  # noqa: E402

failures: list[str] = []


def expect(cond: bool, msg: str) -> None:
    if not cond:
        failures.append(msg)
        print(f"FAIL  {msg}")


report = json.loads((ROOT / "tools" / "build_report.json").read_text())
up = json.loads((ROOT / "tools" / "upstream.json").read_text())

names = [c for c, _t in report["columns"]]
expect(names == gs.UPSTREAM_COLUMNS + gs.ADDED_COLUMNS, f"built columns {names}")
expect(set(names) <= set(make_catalog.COLS), "every built column has a description")
expect(len(gs.LOCATION_TYPES) == 16, "Zenodo lists 16 location types")
expect({t for t, _n in report["location_types"]} <= set(gs.LOCATION_TYPES),
       "every location_type in the data is one Zenodo lists")
expect(set(make_catalog.TYPE_COLOURS) == set(gs.LOCATION_TYPES), "a colour per location type")
expect(sum(n for _y, n in report["years"]) == report["rows"], "year counts add up to the rows")
expect(sum(n for _m, n in report["country_match"]) == report["rows"],
       "country_match counts add up to the rows")
expect(up["file"]["rows"] == report["rows"], "upstream.json records the built row count")
expect(make_catalog.md5_multihash("ab" * 16) == "d50110" + "ab" * 16, "md5 multihash prefix")
expect(build_data.ROW_GROUP % 2048 == 0, "row groups are whole DuckDB vectors")
expect("-z12" in build_data.TIPPECANOE, "tiles reach zoom 12")
expect({"start_year", "duration_days"} <= set(report["tile_columns"]),
       "the tiles carry what the step styles read")
cite = gs.citation(up)
expect(cite.startswith("Mayo, Zlydenko et al. (2026).") and up["doi"] in cite,
       f"citation from the Zenodo record: {cite}")
expect(report["natural_earth"]["sha256"] == gs.NE_SHA256, "build used the pinned Natural Earth")

# A file with another column set exits 2 (needs review) before gpio runs.
import hashlib  # noqa: E402
import tempfile  # noqa: E402
from unittest import mock  # noqa: E402

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as papq  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    (work / "upstream").mkdir()
    bad = work / "upstream" / "x.parquet"
    papq.write_table(pa.table({"uuid": ["a"], "other": [1]}), bad)
    fake = {"record_id": "0", "file": {"key": "x.parquet", "size": bad.stat().st_size,
                                       "md5": hashlib.md5(bad.read_bytes()).hexdigest()}}
    st = work / "upstream.json"
    st.write_text(json.dumps(fake))
    gpio_calls = mock.Mock(side_effect=AssertionError("gpio ran"))
    with mock.patch.object(build_data, "UPSTREAM", st), \
            mock.patch.object(build_data, "natural_earth", lambda w: None), \
            mock.patch.object(build_data, "run", gpio_calls), \
            mock.patch.dict(sys.modules, {"duckdb": None}):  # offline: no DuckDB needed
        try:
            build_data.build(work)
            code = 0
        except SystemExit as exc:
            code = exc.code
        except AssertionError:
            code = "gpio"
    expect(code == 2, f"a changed column set must exit 2 before gpio, got {code}")

if failures:
    raise SystemExit(1)
print("build gates passed")
