#!/usr/bin/env python3
"""Build the flood-events GeoParquet and PMTiles from the Zenodo file of record.

    python3 tools/build_data.py --work ../groundsource-work

Reads:
  tools/upstream.json                     the Zenodo version to build (file key, size, md5)
  <work>/upstream/<file key>              the downloaded file (tools/sync.py fetches it)
  <work>/ne/ne_10m_admin_0_countries.geojson
                                          Natural Earth, fetched here if absent, pinned by sha256
Writes:
  <work>/publish/flood-events/flood-events.parquet   GeoParquet 1.1, Hilbert-sorted, bbox covering
  <work>/publish/flood-events/flood-events.pmtiles   vector tiles for the styles
  tools/build_report.json                            counts and distributions the docs quote

Steps:
1. Check the download against Zenodo's size and md5.
2. Keep every upstream column and value unchanged, in file order, and append
   three country columns. Each row's ST_PointOnSurface is matched to the
   Natural Earth country polygon that contains it; a point in none takes the
   nearest country within gs.NEAREST_MAX_DEG degrees; otherwise NULL.
3. Order: gpio sort hilbert --add-bbox runs first, on Zenodo's file (Hilbert
   order, a bbox struct column with GeoParquet 1.1 covering metadata, ZSTD,
   16,384-row groups); the country columns are then appended with pyarrow,
   keeping gpio's metadata and order. gpio check all must pass.
4. Tile a column subset with tippecanoe (zoom 0 to 12), plus two numbers the
   styles read: start_year and duration_days. Tile an overview layer, events
   per 0.5-degree cell (zoom 0 to 7, complete), and join the two with tile-join.
5. Guards: the row count equals the source's, uuid is unique, the columns are as
   expected, every location_type is one Zenodo lists. A changed column set or an
   unlisted location_type exits 2 (needs review); any other failure exits 1.

The build holds <work>/.build.lock exclusively; tools/upload_data.py takes it shared.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
REPORT = ROOT / "tools" / "build_report.json"

# Zoom 0 to 12: the median footprint is about 7 km2 and the 0.001-degree
# buffered points are about 110 m across, which zoom 12 tiles (about 10 km)
# still resolve. Where a tile is too dense, the densest small polygons are
# dropped at that zoom and kept at the zooms above it.
TIPPECANOE = ["-Z0", "-z12", "--drop-densest-as-needed", "--extend-zooms-if-still-dropping",
              "--order-by=start_year", "--simplification=4", "--no-tile-stats"]
# The density layer: every cell at every zoom, no dropping, no simplification
# (the cells are squares). Zoom 0 to 7, where the styles switch to polygons.
TIPPECANOE_DENSITY = ["-Z0", f"-z{gs.DENSITY_MAXZOOM}", "--no-feature-limit",
                      "--no-tile-size-limit", "--no-simplification", "--no-tile-stats"]
ROW_GROUP = gs.ROW_GROUP
TILE_COLUMNS = ["uuid", "flood_start_date", "flood_end_date", "location_type",
                "english_location_name", "area_km2", "country_iso3"]


def md5_file(path: Path) -> str:
    h = hashlib.md5()  # noqa: S324 - Zenodo publishes md5
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def natural_earth(work: Path) -> Path:
    path = work / "ne" / "ne_10m_admin_0_countries.geojson"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        req = urllib.request.Request(gs.NE_URL, headers={"User-Agent": gs.USER_AGENT})
        with urllib.request.urlopen(req, timeout=300) as r, tmp.open("wb") as f:
            shutil.copyfileobj(r, f)
        tmp.replace(path)
    got = sha256_file(path)
    if got != gs.NE_SHA256:
        raise SystemExit(f"Natural Earth sha256 {got} != pinned {gs.NE_SHA256}")
    return path


def append_columns(sorted_pq: Path, lookup, dest: Path) -> None:
    """Write gpio's sorted file again with the country columns before bbox.

    pyarrow keeps gpio's schema metadata (the geo key with its bbox covering),
    row order and row-group size; only three string columns are added.
    """
    import pyarrow.parquet as papq

    f = papq.ParquetFile(sorted_pq)
    if f.metadata.num_rows != lookup.num_rows:
        raise SystemExit("guard failed: country lookup rows differ from the sorted file")
    meta = f.schema_arrow.metadata
    writer = None
    offset = 0
    try:
        for i in range(f.num_row_groups):
            t = f.read_row_group(i)
            part = lookup.slice(offset, t.num_rows)
            offset += t.num_rows
            at = t.schema.get_field_index("bbox")
            for name in reversed(part.column_names):
                t = t.add_column(at, name, part.column(name))
            t = t.replace_schema_metadata(meta)
            if writer is None:
                writer = papq.ParquetWriter(dest, t.schema, compression="zstd",
                                            compression_level=15)
            writer.write_table(t, row_group_size=ROW_GROUP)
    finally:
        if writer is not None:
            writer.close()


def refuse(reason: str) -> None:
    """A change in the upstream schema: exit 2, which tools/sync.py reports as
    needing a person (a new column set or code list needs reviewed docs)."""
    print(f"needs review: {reason}", file=sys.stderr)
    raise SystemExit(2)


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def build(work: Path) -> None:
    import pyarrow.parquet as papq

    up = json.loads(UPSTREAM.read_text())
    f = up["file"]
    src = work / "upstream" / f["key"]
    if not src.exists():
        raise SystemExit(f"{src} is missing; tools/sync.py downloads it")
    if src.stat().st_size != f["size"] or md5_file(src) != f["md5"]:
        raise SystemExit(f"{src} does not match Zenodo's size and md5 for record {up['record_id']}")
    # The schema check comes first: a changed column set (a renamed geometry
    # column included) exits 2 before gpio sees the file. pyarrow reads only
    # the footer, so this needs no DuckDB extension and no network.
    cols = papq.read_schema(src).names
    if cols != gs.UPSTREAM_COLUMNS:
        refuse(f"upstream columns changed: {cols}")

    import duckdb
    ne = natural_earth(work)

    stage = work / "build"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    out_dir = work / "publish" / gs.COLLECTION
    pq = stage / f"{gs.COLLECTION}.parquet"
    pm = stage / f"{gs.COLLECTION}.pmtiles"

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial; SET geometry_always_xy = true;")
    con.execute(f"CREATE VIEW src AS SELECT * FROM read_parquet('{src}')")
    src_rows = con.execute("SELECT count(*) FROM src").fetchone()[0]

    sorted_pq = stage / "sorted.parquet"
    run(["gpio", "sort", "hilbert", str(src), str(sorted_pq), "--add-bbox",
         "--geoparquet-version", "1.1", "--compression", "zstd",
         "--row-group-size", str(ROW_GROUP)])
    con.execute(f"""CREATE VIEW srt AS SELECT * FROM read_parquet('{sorted_pq}',
                    file_row_number = true)""")
    # Natural Earth codes: ISO_A3_EH is ISO 3166-1 alpha-3 where one applies
    # (France and Norway included, which ISO_A3 leaves as -99); -99 becomes NULL.
    con.execute(f"""
        CREATE TABLE ne AS
        SELECT NULLIF(ISO_A3_EH, '-99') AS iso3, NAME AS name, ADM0_A3 AS adm0,
               ST_GeomFromWKB(ST_AsWKB(geom)) AS geom  -- drop the CRS tag; both are lon/lat
        FROM ST_Read('{ne}')""")
    con.execute("CREATE TABLE pt AS SELECT file_row_number AS r, "
                "ST_GeomFromWKB(ST_AsWKB(ST_PointOnSurface(geometry))) AS p FROM srt")
    con.execute("""
        CREATE TABLE within_ AS
        SELECT pt.r, ne.iso3, ne.name
        FROM pt JOIN ne ON ST_Within(pt.p, ne.geom)
        QUALIFY row_number() OVER (PARTITION BY pt.r ORDER BY ne.adm0) = 1""")
    con.execute(f"""
        CREATE TABLE nearest_ AS
        SELECT pt.r, ne.iso3, ne.name
        FROM pt JOIN ne ON ST_DWithin(pt.p, ne.geom, {gs.NEAREST_MAX_DEG})
        WHERE pt.r NOT IN (SELECT r FROM within_)
        QUALIFY row_number() OVER (PARTITION BY pt.r
                                   ORDER BY ST_Distance(pt.p, ne.geom), ne.adm0) = 1""")
    lookup = con.sql("""
        SELECT coalesce(w.iso3, n.iso3) AS country_iso3,
               coalesce(w.name, n.name) AS country_name,
               CASE WHEN w.r IS NOT NULL THEN 'within'
                    WHEN n.r IS NOT NULL THEN 'nearest' END AS country_match
        FROM pt LEFT JOIN within_ w USING (r) LEFT JOIN nearest_ n USING (r)
        ORDER BY pt.r""").to_arrow_table()
    append_columns(sorted_pq, lookup, pq)
    sorted_pq.unlink()
    check = subprocess.run(["gpio", "check", "all", str(pq)], capture_output=True, text=True)
    if check.returncode != 0:
        print(check.stdout, check.stderr, sep="\n", file=sys.stderr)
        raise SystemExit("guard failed: gpio check all")

    con.execute(f"CREATE VIEW out AS SELECT * FROM read_parquet('{pq}')")
    out_cols = [(r[0], r[1]) for r in con.execute("DESCRIBE out").fetchall()]
    names = [c for c, _ in out_cols]
    if names != gs.UPSTREAM_COLUMNS + gs.ADDED_COLUMNS:
        raise SystemExit(f"guard failed: output columns {names}")
    rows, uniq = con.execute("SELECT count(*), count(DISTINCT uuid) FROM out").fetchone()
    if rows != src_rows or uniq != rows:
        raise SystemExit(f"guard failed: rows {rows}, distinct uuid {uniq}, source {src_rows}")
    if f.get("rows") is not None and rows != f["rows"]:
        raise SystemExit(f"guard failed: {rows} rows, upstream.json expects {f['rows']}")
    odd = con.execute("SELECT DISTINCT location_type FROM out").fetchall()
    unknown = sorted({v for (v,) in odd} - set(gs.LOCATION_TYPES))
    if unknown:
        refuse(f"undocumented location_type {unknown}")
    # The copied columns must hash the same as the source's (order-free).
    h_src = con.execute("SELECT bit_xor(hash(uuid, flood_start_date, flood_end_date, "
                        "ST_AsWKB(geometry), area_km2, english_location_name, location_type, "
                        "earliest_publish_date, latest_publish_date)) FROM src").fetchone()[0]
    h_out = con.execute("SELECT bit_xor(hash(uuid, flood_start_date, flood_end_date, "
                        "ST_AsWKB(geometry), area_km2, english_location_name, location_type, "
                        "earliest_publish_date, latest_publish_date)) FROM out").fetchone()[0]
    if h_src != h_out:
        raise SystemExit("guard failed: an upstream value changed in the copy")

    # Tiles: GeoJSON sequence of the tile columns, then tippecanoe.
    seq = stage / "tiles.geojsonl"
    tc = ", ".join(TILE_COLUMNS)
    con.execute(f"""
        COPY (SELECT {tc},
                     CAST(substr(flood_start_date, 1, 4) AS INTEGER) AS start_year,
                     CAST(flood_end_date::DATE - flood_start_date::DATE AS INTEGER) + 1
                         AS duration_days,
                     geometry
              FROM out) TO '{seq}' (FORMAT gdal, DRIVER 'GeoJSONSeq')""")
    events_pm = stage / "events.pmtiles"
    run(["tippecanoe", "-o", str(events_pm), "--force", "-q", "-l", gs.LAYER, *TIPPECANOE,
         str(seq)])
    seq.unlink()
    # The overview layer: events counted per grid cell (by the point on surface),
    # complete at every zoom it covers, for the zooms where the polygons are too
    # small to see and are thinned.
    grid = stage / "density.geojsonl"
    d = gs.DENSITY_CELL_DEG
    con.execute(f"""
        COPY (SELECT count(*)::INTEGER AS events,
                     ST_MakeEnvelope(cx * {d}, cy * {d}, (cx + 1) * {d}, (cy + 1) * {d})
                         AS geometry
              FROM (SELECT floor(ST_X(p) / {d})::INTEGER AS cx,
                           floor(ST_Y(p) / {d})::INTEGER AS cy
                    FROM (SELECT ST_PointOnSurface(geometry) AS p FROM out))
              GROUP BY cx, cy) TO '{grid}' (FORMAT gdal, DRIVER 'GeoJSONSeq')""")
    density_pm = stage / "density.pmtiles"
    run(["tippecanoe", "-o", str(density_pm), "--force", "-q", "-l", gs.DENSITY_LAYER,
         *TIPPECANOE_DENSITY, str(grid)])
    grid.unlink()
    run(["tile-join", "-o", str(pm), "--force", "-q", "--no-tile-size-limit",
         str(events_pm), str(density_pm)])
    events_pm.unlink()
    density_pm.unlink()

    report = measure(con, up, rows, out_cols)
    report["tippecanoe"] = TIPPECANOE
    report["tippecanoe_density"] = TIPPECANOE_DENSITY
    report["tile_columns"] = TILE_COLUMNS + ["start_year", "duration_days"]
    report["natural_earth"] = {"version": gs.NE_VERSION, "url": gs.NE_URL,
                               "sha256": gs.NE_SHA256}
    report["parquet_sha256"] = sha256_file(pq)

    # Promote: the marker tells tools/upload_data.py a swap is in progress.
    out_dir.mkdir(parents=True, exist_ok=True)
    marker = out_dir.parent / ".promotion-incomplete"
    marker.touch()
    for p in (pq, pm):
        shutil.move(str(p), out_dir / p.name)
    marker.unlink()
    shutil.rmtree(stage, ignore_errors=True)
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(f"built {rows:,} rows into {out_dir}")


def measure(con, up: dict, rows: int, cols: list) -> dict:
    q = lambda s: con.execute(s).fetchall()  # noqa: E731
    one = lambda s: con.execute(s).fetchone()  # noqa: E731
    bbox = one("SELECT min(bbox.xmin), min(bbox.ymin), max(bbox.xmax), max(bbox.ymax) FROM out")
    dates = one("SELECT min(flood_start_date), max(flood_start_date), max(flood_end_date), "
                "min(earliest_publish_date), max(latest_publish_date) FROM out")
    dur = "flood_end_date::DATE - flood_start_date::DATE"
    return {
        "record_id": up["record_id"],
        "rows": rows,
        "columns": [[c, t] for c, t in cols],
        "bbox": [round(v, 6) for v in bbox],
        "first_start": dates[0], "last_start": dates[1], "last_end": dates[2],
        "first_publish": dates[3], "last_publish": dates[4],
        "years": q("SELECT substr(flood_start_date, 1, 4) AS y, count(*) FROM out "
                   "GROUP BY 1 ORDER BY 1"),
        "location_types": q("SELECT location_type, count(*) FROM out GROUP BY 1 ORDER BY 2 DESC, 1"),
        "geometry_types": q("SELECT ST_GeometryType(geometry)::VARCHAR, count(*) FROM out "
                            "GROUP BY 1 ORDER BY 2 DESC"),
        "duration_days": {
            "single_day": one(f"SELECT count(*) FROM out WHERE {dur} = 0")[0],
            "over_7_days": one(f"SELECT count(*) FROM out WHERE {dur} + 1 > 7")[0],
            "max": one(f"SELECT max({dur}) + 1 FROM out")[0],
        },
        "area_km2": dict(zip(["min", "p50", "p90", "max", "mean"], [round(v, 6) for v in one(
            "SELECT min(area_km2), quantile_cont(area_km2, 0.5), quantile_cont(area_km2, 0.9), "
            "max(area_km2), avg(area_km2) FROM out")])),
        "published_after_end": one("SELECT count(*) FROM out "
                                   "WHERE earliest_publish_date > flood_end_date")[0],
        "country_match": q("SELECT coalesce(country_match, 'none'), count(*) FROM out "
                           "GROUP BY 1 ORDER BY 2 DESC"),
        "density": dict(zip(["cells", "max_events"], one(f"""
            SELECT count(*), max(n) FROM (
              SELECT count(*) AS n FROM (SELECT ST_PointOnSurface(geometry) AS p FROM out)
              GROUP BY floor(ST_X(p) / {gs.DENSITY_CELL_DEG}),
                       floor(ST_Y(p) / {gs.DENSITY_CELL_DEG}))"""))),
        "countries": one("SELECT count(DISTINCT country_iso3) FROM out")[0],
        "top_countries": q("SELECT country_iso3, any_value(country_name), count(*) FROM out "
                           "WHERE country_iso3 IS NOT NULL GROUP BY 1 ORDER BY 3 DESC, 1 LIMIT 15"),
        "name_without_iso3": q("SELECT country_name, count(*) FROM out WHERE country_iso3 IS NULL "
                               "AND country_name IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args()
    work = a.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    with (work / ".build.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        build(work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
