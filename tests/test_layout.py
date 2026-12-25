#!/usr/bin/env python3
"""Layout, item-mirror, licence, provenance and style gates.

1. The root links exactly the one collection in tools/gs.py.
2. A single-file collection (one GeoParquet) exposes it as a collection-level
   `data` asset with no items (PORTO-CORE-017), so it is exempt from the item
   mirror. A collection with item links MUST publish `items.parquet` with role
   `collection-mirror` (PORTO-FMT-040, PORTO-FMT-041); the test fails if one is
   missing.
3. The root and the collection carry CC-BY-4.0, the licence link and a cite-as
   link to the Zenodo DOI tools/upstream.json records.
4. The source asset and via link name the Zenodo record and file the build
   converted, with Zenodo's size and md5 (as a multihash).
5. The collection has a PMTiles link with layers, exactly one default style and
   a thumbnail; every style reads that PMTiles and layer; every `match` label
   exists in the data and every populated value has one (the legend rule); every
   `step` style reads a tile attribute; the overview layer hands over to the
   polygons at the same zoom.
6. Every data, style and thumbnail asset has file:size and file:checksum
   (PTL-AST-003); for files in git both must match. With LAYOUT_DATA_DIR=<publish
   dir> the data files are checked too.

    python3 tests/test_layout.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import gs  # noqa: E402

CAT = ROOT / "catalog"
CID = gs.COLLECTION
failures: list[str] = []


def fail(msg: str) -> None:
    failures.append(msg)
    print(f"FAIL  {msg}")


def load(p: Path) -> dict:
    return json.loads(p.read_text())


def links(obj: dict) -> set[tuple[str, str]]:
    return {(link["rel"], link["href"]) for link in obj["links"]}


def multihash(path: Path) -> str:
    return "1220" + hashlib.sha256(path.read_bytes()).hexdigest()


report = load(ROOT / "tools" / "build_report.json")
up = load(ROOT / "tools" / "upstream.json")
DATA_DIR = (Path(os.environ["LAYOUT_DATA_DIR"]).resolve()
            if os.environ.get("LAYOUT_DATA_DIR") else None)
root = load(CAT / "catalog.json")
coll_path = CAT / CID / "collection.json"
coll = load(coll_path)

children = [link["href"] for link in root["links"] if link["rel"] == "child"]
if children != [f"./{CID}/collection.json"]:
    fail(f"root child links {children}")
if report["record_id"] != up["record_id"]:
    fail(f"build report record {report['record_id']} is not {up['record_id']}")

doi = f"https://doi.org/{up['doi']}"
for obj, where in ((root, "catalog.json"), (coll, CID)):
    if obj.get("license") != gs.LICENSE_ID:
        fail(f"{where}: license {obj.get('license')!r}")
    if ("license", gs.LICENSE_URL) not in links(obj):
        fail(f"{where}: no license link")
    if ("cite-as", doi) not in links(obj):
        fail(f"{where}: no cite-as link to {doi}")
    if ("via", up["record_url"]) not in links(obj):
        fail(f"{where}: no via link to {up['record_url']}")
    if obj.get("updated") != up["synced"]:
        fail(f"{where}: updated is not the sync time")

if coll.get("sci:doi") != up["doi"]:
    fail("sci:doi is not the record DOI")

assets = coll["assets"]
for key, a in assets.items():
    for f in ("file:size", "file:checksum"):
        if f not in a:
            fail(f"asset {key} has no {f}")
    href = a["href"]
    if "source" in a["roles"]:
        continue
    if not href.startswith("./") or ".." in href:
        fail(f"asset {key} href {href!r} is not inside the collection folder")
        continue
    local = coll_path.parent / href
    if local.is_file():
        if a.get("file:size") != local.stat().st_size or a.get("file:checksum") != multihash(local):
            fail(f"asset {key}: file:size/file:checksum do not match {href}")
    elif DATA_DIR and set(a["roles"]) & {"data", "visual"}:
        built = DATA_DIR / CID / href[2:]
        if not built.is_file():
            fail(f"asset {key}: {built} is missing from the local build")
        elif a.get("file:size") != built.stat().st_size or a.get("file:checksum") != multihash(built):
            fail(f"asset {key}: file:size/file:checksum do not match {built}")

src = assets.get("source", {})
f = up["file"]
if (src.get("href") != f["url"] or src.get("file:size") != f["size"]
        or src.get("file:checksum") != "d50110" + f["md5"] or src.get("roles") != ["source"]):
    fail("source asset is not Zenodo's file with Zenodo's size and md5")

items = [link for link in coll["links"] if link["rel"] == "item"]
data = [k for k, a in assets.items() if "data" in a.get("roles", [])]
if items:
    if not any("collection-mirror" in a.get("roles", []) and a["href"] == "./items.parquet"
               for a in assets.values()):
        fail(f"{len(items)} items but no items.parquet collection-mirror asset")
elif data != ["data"]:
    fail(f"single-file collection needs exactly one collection-level data asset, has {data}")
if assets.get("data", {}).get("table:row_count") != report["rows"]:
    fail("data table:row_count is not the build's")
if "thumbnail" not in assets:
    fail("no thumbnail asset")
if [c["name"] for c in coll["table:columns"]] != gs.UPSTREAM_COLUMNS + gs.ADDED_COLUMNS:
    fail("table:columns do not list the built columns in order")
if any(len(c.get("description", "")) < 20 for c in coll["table:columns"]):
    fail("a column has no real description")

pm = [link for link in coll["links"] if link["rel"] == "pmtiles"]
LAYERS = [gs.LAYER, gs.DENSITY_LAYER]
if len(pm) != 1 or pm[0].get("pmtiles:layers") != LAYERS:
    fail(f"needs one pmtiles link with pmtiles:layers {LAYERS}")
styles = {k: a for k, a in assets.items() if "style" in a.get("roles", [])}
defaults = [k for k, a in styles.items() if "default" in a["roles"]]
if len(defaults) != 1:
    fail(f"{len(defaults)} default styles")
types_present = {t for t, _n in report["location_types"]}
tile_cols = {gs.LAYER: set(report["tile_columns"]), gs.DENSITY_LAYER: {"events"}}
for key, a in styles.items():
    style = load(coll_path.parent / a["href"])
    for name, s in style["sources"].items():
        if s.get("url") != f"pmtiles://../{CID}.pmtiles":
            fail(f"{key}: source {name} url {s.get('url')}")
    for layer in style["layers"]:
        if layer.get("source-layer") not in LAYERS:
            fail(f"{key}: layer {layer['id']} reads {layer.get('source-layer')!r}")
            continue
        expr = layer.get("paint", {}).get("fill-color")
        if not isinstance(expr, list):
            continue
        if expr[1][1] not in tile_cols[layer["source-layer"]]:
            fail(f"{key}: reads {expr[1][1]!r}, which the tiles do not carry")
        if expr[0] == "match":
            labels = set(expr[2:-1:2])
            for lb in sorted(labels - types_present):
                fail(f"{key}: legend lists {lb!r}, which the data does not have")
            for lb in sorted(types_present - labels):
                fail(f"{key}: {lb!r} has no colour")
        elif expr[0] != "step":
            fail(f"{key}: fill-color is {expr[0]}, which gives no legend")

    zooms = {lyr["source-layer"]: (lyr.get("minzoom"), lyr.get("maxzoom"))
             for lyr in style["layers"] if lyr["type"] == "fill"}
    if zooms.get(gs.DENSITY_LAYER, (None, None))[1] != gs.DENSITY_MAXZOOM or \
            zooms.get(gs.LAYER, (None, None))[0] != gs.DENSITY_MAXZOOM:
        fail(f"{key}: the overview and the polygons do not hand over at z{gs.DENSITY_MAXZOOM}")

if failures:
    raise SystemExit(1)
print("layout, item-mirror, licence, provenance and style gates passed")
