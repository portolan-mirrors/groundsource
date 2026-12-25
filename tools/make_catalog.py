#!/usr/bin/env python3
"""Write the STAC metadata, styles and READMEs under catalog/.

    python3 tools/make_catalog.py [--data-dir ../groundsource-work/publish]

Inputs:
  tools/gs.py               facts about the upstream record and the country lookup
  tools/upstream.json       what the last sync saw on Zenodo (tools/sync.py)
  tools/build_report.json   what the last build measured (tools/build_data.py)
  <data-dir>/flood-events/  the built files, for file:size and file:checksum.
                            Without --data-dir the values already in the JSON are kept.

Generated, never hand-edited: catalog.json, collection.json, styles/*.json and
both README.md files. The AGENTS.md files are hand-written and this script never
touches them. Running it twice changes nothing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
CID = gs.COLLECTION
PUBLIC = f"https://data.source.coop/portolan-mirrors/{gs.SLUG}"
HOSTING = f"https://source.coop/portolan-mirrors/{gs.SLUG}"
REPO = f"https://github.com/portolan-mirrors/{gs.SLUG}"
BROWSER = "https://browser.portolan-sdi.org/#/external/"
CONTACT = "nissim@radiant.earth"
SCHEMA = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
FILE_EXT = "https://stac-extensions.github.io/file/v2.1.0/schema.json"
TABLE_EXT = "https://stac-extensions.github.io/table/v1.2.0/schema.json"
WEBMAP_EXT = "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json"
SCI_EXT = "https://stac-extensions.github.io/scientific/v1.0.0/schema.json"
ROOT_TITLE = "Groundsource: flood events from news (Google Research)"
TITLE = "Groundsource flood events"
BASEMAP_CREDIT = ("Esri World Light Gray Base basemap: Esri, HERE, Garmin, (c) OpenStreetMap "
                  "contributors, and the GIS user community")
KEYWORDS = ["floods", "flood events", "flash floods", "disasters", "natural hazards", "news",
            "media-derived data", "large language models", "Gemini", "global", "Groundsource",
            "Google Research"]

PROVIDERS = [
    {"name": "Google Research (Groundsource team: Mayo, Zlydenko et al.)",
     "description": "Extracts the flood events from news articles with Gemini, maps them to "
                    "place polygons from Google's WebRef index or the Google Maps Geocoding API, and publishes the dataset on Zenodo under CC BY 4.0.",
     "roles": ["producer", "licensor"],
     "url": gs.BLOG_URL},
    {"name": "Portolan Mirrors",
     "description": "Copies the Zenodo parquet unchanged, adds a bbox column, Hilbert order "
                    "and three country columns derived from Natural Earth, builds the PMTiles, "
                    "styles, thumbnail and documentation, and hosts the mirror on Source "
                    "Cooperative.",
     "roles": ["processor", "host"],
     "url": REPO,
     "email": CONTACT},
]

TYPE_MAP = {"VARCHAR": "string", "INTEGER": "int32", "BIGINT": "int64", "DOUBLE": "float64",
            "BLOB": "binary", "GEOMETRY": "binary"}

# Column descriptions. Upstream columns quote the Zenodo record's schema
# (marked "Zenodo:"); the rest is measured (build_report.json) or ours.
COLS = {
    "uuid": "Zenodo: \"Unique identifier for each event record.\" A UUID string; unique in "
            "this version (the build checks it). Not documented as stable across versions.",
    "flood_start_date": "Zenodo: \"Start date of the detected flood event (YYYY-MM-DD).\" "
                        "Stored as text, as upstream; cast with `flood_start_date::DATE`. "
                        "Range in this version: {first_start} to {last_start}.",
    "flood_end_date": "Zenodo: \"End date of the detected flood event (YYYY-MM-DD); identical "
                      "to flood_start_date for single-day events.\" Text. {single:,} events "
                      "are single-day; the longest spans {maxdur} days (inclusive).",
    "geometry": "Zenodo: \"Spatial boundary of the reported location (simplified "
                "administrative or feature polygon, buffered polyline, or 0.001°-buffered "
                "point).\" WKB Polygon or MultiPolygon in OGC:CRS84 (WGS 84 longitude, "
                "latitude), as upstream. It is the boundary of the place the news named, not "
                "a mapped flood extent.",
    "area_km2": "Zenodo: \"Geodesic area of the reported location geometry on the WGS 84 "
                "ellipsoid in square kilometers.\" Median {p50:.2f} km², maximum {amax:,.0f} km².",
    "english_location_name": "Zenodo: \"English or Latin-script name of the mapped geographic "
                             "entity.\" Not unique: the same place recurs in many events.",
    "location_type": "Zenodo: \"Geographic feature category of the mapped entity\", one of 16 "
                     "values (ADMIN_AREA2 to ADMIN_AREA5, LOCALITY, SUBLOCALITY, ISLAND, "
                     "WATER_BODY, NATURAL_FEATURE, ROUTE, TRAIL, POINT_OF_INTEREST, PARK, "
                     "WATER_INFRASTRUCTURE, TRANSPORT_INFRASTRUCTURE, CRITICAL_FACILITY). "
                     "Zenodo lists the values but does not define them, and gives no level "
                     "numbering (no ADMIN_AREA1 occurs). Counts are in the README.",
    "earliest_publish_date": "Zenodo: \"Earliest localized publication date (YYYY-MM-DD) "
                             "among the corroborating news articles.\" Text. Never before "
                             "`flood_start_date`; after `flood_end_date` for {late:,} events.",
    "latest_publish_date": "Zenodo: \"Latest localized publication date (YYYY-MM-DD) among "
                           "the corroborating news articles.\" Text.",
    "country_iso3": "Added by this mirror, not by Google. ISO 3166-1 alpha-3 code of the "
                    "Natural Earth {ne} country (`ISO_A3_EH`) that contains the geometry's "
                    "`ST_PointOnSurface`, or the nearest one within {deg}° when none contains "
                    "it. NULL where Natural Earth has no ISO code (Kosovo, Somaliland, "
                    "N. Cyprus and other disputed or special areas: `country_name` is still "
                    "set) or no country is near. De facto boundaries, not a legal statement.",
    "country_name": "Added by this mirror. Natural Earth `NAME` of the same country.",
    "country_match": "Added by this mirror. How the country was assigned: `within` (the point "
                     "is inside the country polygon), `nearest` (the closest country within "
                     "{deg}°), or NULL (none). Counts: {matches}.",
    "bbox": "Added by this mirror. The geometry's bounding box (xmin, ymin, xmax, ymax), the "
            "GeoParquet 1.1 covering column, for fast spatial filters.",
}

YEAR_STEPS = [(2010, "#fde0c5"), (2015, "#facba6"), (2018, "#f8b58b"), (2020, "#f59e72"),
              (2022, "#f2855d"), (2024, "#ef6a4c"), (2025, "#de4d47"), (2026, "#b13f64")]
YEAR_FIRST = "#feede1"
YEAR_LABELS = ["2000 to 2009", "2010 to 2014", "2015 to 2017", "2018 to 2019",
               "2020 to 2021", "2022 to 2023", "2024", "2025", "2026"]
DUR_STEPS = [(2, "#c6dbef"), (3, "#9ecae1"), (5, "#6baed6"), (8, "#3182bd"), (15, "#08519c")]
DUR_FIRST = "#deebf7"
TYPE_COLOURS = {
    "ADMIN_AREA2": "#5e3c99", "ADMIN_AREA3": "#8073ac", "ADMIN_AREA4": "#b2abd2",
    "ADMIN_AREA5": "#d8daeb", "LOCALITY": "#e66101", "SUBLOCALITY": "#fdb863",
    "ISLAND": "#1b9e77", "WATER_BODY": "#1f78b4", "NATURAL_FEATURE": "#66a61e",
    "PARK": "#a6d854", "ROUTE": "#636363", "TRAIL": "#969696",
    "TRANSPORT_INFRASTRUCTURE": "#252525", "WATER_INFRASTRUCTURE": "#a6cee3",
    "CRITICAL_FACILITY": "#e7298a", "POINT_OF_INTEREST": "#f781bf",
}


def multihash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def file_info(path: Path) -> dict:
    return {"file:size": path.stat().st_size, "file:checksum": multihash(path)}


def md5_multihash(hexdigest: str) -> str:
    """multihash of an md5 digest: code 0xd5 (varint d5 01), length 0x10."""
    return "d50110" + hexdigest


def browser(url: str) -> str:
    return BROWSER + url.removeprefix("https://")


def nav_links(json_url: str, title: str) -> list[dict]:
    return [
        {"rel": "alternate", "href": browser(json_url), "type": "text/html",
         "title": f"{title} in the Portolan data browser"},
        {"rel": "vcs", "href": REPO, "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": REPO + "/issues", "type": "text/html", "title": "Issue tracker"},
        {"rel": "about", "href": HOSTING, "type": "text/html",
         "title": "Hosting page on Source Cooperative"},
    ]


def nav_line(json_url: str) -> str:
    return (f"[Open in data browser]({browser(json_url)}) · [Source repository]({REPO}) · "
            f"[Report a problem]({REPO}/issues) · [Hosting repository]({HOSTING})")


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def write_text(path: Path, text: str) -> None:
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def zenodo_doi_url(up: dict) -> str:
    return f"https://doi.org/{up['doi']}"


def kept(old_assets: dict, key: str) -> dict:
    a = old_assets.get(key, {})
    if "file:checksum" not in a:
        raise SystemExit(f"no previous checksum for {key}; pass --data-dir")
    return {k: a[k] for k in ("file:size", "file:checksum")}


# --- styles ------------------------------------------------------------------
# The darker six of ColorBrewer's 9-class BuPu: its two palest steps
# (#edf8fb, #bfd3e6, the 6-class scheme's first two) vanished on the light
# grey basemap, and most cells hold fewer than ten events.
DENSITY_STEPS = [(2, "#8c96c6"), (10, "#8c6bb1"), (50, "#88419d"), (200, "#810f7c"),
                 (1000, "#4d004b")]
DENSITY_FIRST = "#9ebcda"
DENSITY_LABELS = "1, 2 to 9, 10 to 49, 50 to 199, 200 to 999, 1,000 or more"


def density_layer() -> dict:
    colour = ["step", ["get", "events"], DENSITY_FIRST]
    for lo, col in DENSITY_STEPS:
        colour += [lo, col]
    return {"id": "event-density", "type": "fill", "source": CID,
            "source-layer": gs.DENSITY_LAYER, "maxzoom": gs.DENSITY_MAXZOOM,
            "paint": {"fill-color": colour, "fill-opacity": 0.85}}


def fill_style(name: str, desc: str, colour: list, opacity=0.75) -> dict:
    return {"version": 8, "name": name,
            "metadata": {"portolan:collection": CID, "description": desc},
            "sources": {CID: {"type": "vector", "url": f"pmtiles://../{CID}.pmtiles",
                              "attribution": gs.ATTRIBUTION}},
            "layers": [
                density_layer(),
                {"id": "flood-events", "type": "fill", "source": CID, "source-layer": gs.LAYER,
                 "minzoom": gs.DENSITY_MAXZOOM,
                 "paint": {"fill-color": colour, "fill-opacity": opacity}},
                {"id": "flood-events-outline", "type": "line", "source": CID,
                 "source-layer": gs.LAYER, "minzoom": 9,
                 "paint": {"line-color": "#4d4d4d", "line-width": 0.4, "line-opacity": 0.6}}]}


OVERVIEW = f" Below zoom {gs.DENSITY_MAXZOOM}: the event-density overview."
DENSITY_NOTE = (f" Below zoom {gs.DENSITY_MAXZOOM} every style shows the overview instead: "
                f"events per {gs.DENSITY_CELL_DEG}° cell (`event_density` layer, by each "
                f"geometry's point on surface), in purples: {DENSITY_LABELS}.")


def styles(rep: dict) -> list[tuple[str, str, str, dict]]:
    year = ["step", ["get", "start_year"], YEAR_FIRST]
    for lo, col in YEAR_STEPS:
        year += [lo, col]
    year_desc = ("Year the flood started (`start_year`, from `flood_start_date`), from pale "
                 "for 2000 to 2009 to dark for 2026. Newer events draw on top. The bins widen "
                 "into the past because older years hold few events: "
                 + ", ".join(YEAR_LABELS) + "." + OVERVIEW)
    types = [t for t, _n in rep["location_types"]]
    unknown = sorted(set(types) - set(TYPE_COLOURS))
    if unknown:
        raise SystemExit(f"no colour for location_type {unknown}")
    tmatch = ["match", ["get", "location_type"]]
    for t in gs.LOCATION_TYPES:
        if t in types:
            tmatch += [t, TYPE_COLOURS[t]]
    tmatch.append("#cccccc")
    type_desc = ("Kind of place the news named (`location_type`): purples for administrative "
                 "areas, oranges for localities, greens and blues for natural features and "
                 "water, greys for routes and transport, pinks for facilities and points of "
                 "interest." + OVERVIEW)
    dur = ["step", ["get", "duration_days"], DUR_FIRST]
    for lo, col in DUR_STEPS:
        dur += [lo, col]
    dur_desc = ("Reported duration in days (`duration_days` = `flood_end_date` - "
                "`flood_start_date` + 1): 1 day, 2 days, 3 to 4, 5 to 7, 8 to 14, 15 or more. "
                "Darker is longer." + OVERVIEW)
    return [
        ("by-year", "Flood events by start year", year_desc,
         fill_style("Groundsource flood events by start year", year_desc, year)),
        ("location-type", "Flood events by kind of place", type_desc,
         fill_style("Groundsource flood events by kind of place", type_desc, tmatch)),
        ("duration", "Flood events by reported duration", dur_desc,
         fill_style("Groundsource flood events by reported duration", dur_desc, dur)),
    ]


def col_type(t: str) -> str:
    if t.startswith("STRUCT"):
        return "struct"
    return TYPE_MAP[t.split("(")[0]]


def fmt_ctx(rep: dict) -> dict:
    return {"first_start": rep["first_start"], "last_start": rep["last_start"],
            "single": rep["duration_days"]["single_day"], "maxdur": rep["duration_days"]["max"],
            "p50": rep["area_km2"]["p50"], "amax": rep["area_km2"]["max"],
            "late": rep["published_after_end"], "ne": f"1:10m Admin 0 {gs.NE_VERSION}",
            "deg": gs.NEAREST_MAX_DEG,
            "matches": ", ".join(f"`{m}` {n:,}" if m != "none" else f"NULL {n:,}"
                                 for m, n in rep["country_match"])}


def table_columns(rep: dict) -> list[dict]:
    ctx = fmt_ctx(rep)
    out = []
    for name, t in rep["columns"]:
        if name not in COLS:
            raise SystemExit(f"column {name} has no description in COLS")
        out.append({"name": name, "type": col_type(t), "description": COLS[name].format(**ctx)})
    return out


def thumb_asset(cdir: Path) -> dict:
    if not (cdir / "thumbnail.png").exists():
        return {}
    return {"thumbnail": {"href": "./thumbnail.png", "type": "image/png",
                          "title": f"{TITLE}: default style over a light basemap",
                          "description": "Rendered by tools/thumbnail.py from the published "
                                         "PMTiles and the default style, over the "
                                         f"{BASEMAP_CREDIT} (Esri's terms, not CC BY 4.0).",
                          "roles": ["thumbnail"], **file_info(cdir / "thumbnail.png")}}


DESCRIPTION = (
    "Groundsource version {vindex}, Google Research's global record of **{rows:,} flood "
    "events** from {y0} to {y1}, extracted from news articles with Gemini and mapped to the "
    "boundary of each place the news named ([Zenodo record]({rec}), {lic}). One row is one "
    "place flooded over a run of days, so one storm gives many rows. The parquet is "
    "Google's file with every value unchanged, plus a bbox column, Hilbert order and three "
    "country columns this mirror derived from Natural Earth; PMTiles draw it in the data "
    "browser. Coverage follows digital news: it grows sharply after 2010 and is thin where "
    "news is sparse or in unsupported languages. Read the [agent guide](AGENTS.md) before "
    "you count events.")


def collection(rep: dict, up: dict, data_dir: Path | None) -> dict:
    cdir = CAT / CID
    old = json.loads((cdir / "collection.json").read_text()) if (cdir / "collection.json").exists() else {}
    old_assets = old.get("assets", {})

    def info(key: str, name: str) -> dict:
        if data_dir is not None:
            return file_info(data_dir / CID / name)
        return kept(old_assets, key)

    style_assets = {}
    for sid, stitle, sdesc, style in styles(rep):
        path = cdir / "styles" / f"{sid}.json"
        dump(path, style)
        roles = ["style", "default"] if sid == "by-year" else ["style"]
        style_assets[f"style-{sid}"] = {
            "href": f"./styles/{sid}.json", "type": "application/vnd.mapbox.style+json",
            "title": stitle, "description": sdesc, "roles": roles, **file_info(path)}
    f = up["file"]
    pm_title = f"{TITLE}, PMTiles (layers: {gs.LAYER}, {gs.DENSITY_LAYER})"
    url = f"{PUBLIC}/{CID}/collection.json"
    assets = {
        "data": {"href": f"./{CID}.parquet", "type": "application/vnd.apache.parquet",
                 "title": f"{TITLE}, GeoParquet (Google's columns unchanged, plus bbox and country)",
                 "description": "Every row and value of the Zenodo file, Hilbert-sorted, as "
                                "GeoParquet 1.1 with a bbox covering column, ZSTD and "
                                f"{gs.ROW_GROUP:,}-row groups, plus `country_iso3`, `country_name` and "
                                "`country_match` derived by this mirror.",
                 "roles": ["data"], **info("data", f"{CID}.parquet"),
                 "table:primary_geometry": "geometry", "table:row_count": rep["rows"]},
        "pmtiles": {"href": f"./{CID}.pmtiles", "type": "application/vnd.pmtiles",
                    "title": pm_title,
                    "description": "Vector tiles, zoom 0 to 12, for the styles below. Layer "
                                   f"`{gs.LAYER}` carries "
                                   + ", ".join(f"`{c}`" for c in rep["tile_columns"])
                                   + "; `start_year` and `duration_days` exist only in the "
                                   "tiles. At low zooms the densest small polygons are dropped "
                                   "from crowded tiles; every event is in the zoom 12 tiles "
                                   f"and in the GeoParquet. Layer `{gs.DENSITY_LAYER}`, zoom 0 "
                                   f"to {gs.DENSITY_MAXZOOM}, is a complete overview: "
                                   f"{rep['density']['cells']:,} cells of "
                                   f"{gs.DENSITY_CELL_DEG}° with `events`, the number of "
                                   "events whose point on surface falls in the cell (up to "
                                   f"{rep['density']['max_events']:,}).",
                    "roles": ["visual"], **info("pmtiles", f"{CID}.pmtiles"),
                    "pmtiles:layers": [gs.LAYER, gs.DENSITY_LAYER]},
        **style_assets,
        **thumb_asset(cdir),
        "source": {"href": f["url"], "type": "application/vnd.apache.parquet",
                   "title": f"{f['key']} on Zenodo, record {up['record_id']} (original file)",
                   "description": "The file this collection was built from, at Zenodo. "
                                  "The checksum is Zenodo's own md5.",
                   "roles": ["source"], "file:size": f["size"],
                   "file:checksum": md5_multihash(f["md5"])},
    }
    bbox = rep["bbox"]
    coll = {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": [SCHEMA, FILE_EXT, TABLE_EXT, WEBMAP_EXT, SCI_EXT],
        "id": CID,
        "title": TITLE,
        "description": DESCRIPTION.format(
            vindex=(up.get("version_index") or 0) + 1, rows=rep["rows"],
            y0=rep["first_start"][:4], y1=rep["last_end"][:4],
            rec=up["record_url"], lic=f"[CC BY 4.0]({gs.LICENSE_URL})"),
        "license": gs.LICENSE_ID,
        "keywords": KEYWORDS,
        "providers": PROVIDERS,
        "attribution": gs.ATTRIBUTION,
        "sci:doi": up["doi"],
        "sci:citation": gs.citation(up),
        "sci:publications": [{"doi": gs.PAPER_DOI, "citation": "Mayo, R., Zlydenko, O., et al. "
                              "(2026). Groundsource: A Dataset of Flood Events from News. "
                              "EarthArXiv preprint (unreviewed), version 1."}],
        "extent": {"spatial": {"bbox": [bbox]},
                   "temporal": {"interval": [[f"{rep['first_start']}T00:00:00Z",
                                              f"{rep['last_end']}T23:59:59Z"]]}},
        "updated": up["synced"],
        "groundsource:zenodo_record": up["record_id"],
        "groundsource:zenodo_published": up["publication_date"],
        "assets": assets,
        "links": [
            {"rel": "root", "href": "../catalog.json", "type": "application/json",
             "title": ROOT_TITLE},
            {"rel": "parent", "href": "../catalog.json", "type": "application/json",
             "title": ROOT_TITLE},
            {"rel": "self", "href": url, "type": "application/json", "title": TITLE},
            {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
             "title": "Collection README"},
            {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
             "title": "Collection agent guide"},
            {"rel": "via", "href": up["record_url"], "type": "text/html",
             "title": f"Zenodo record {up['record_id']} (original source)"},
            {"rel": "license", "href": gs.LICENSE_URL, "type": "text/html",
             "title": gs.LICENSE_NAME},
            {"rel": "cite-as", "href": zenodo_doi_url(up), "type": "text/html",
             "title": f"Dataset DOI {up['doi']}"},
            {"rel": "related", "href": gs.PAPER_URL, "type": "text/html",
             "title": gs.PAPER_TITLE},
            {"rel": "related", "href": gs.BLOG_URL, "type": "text/html",
             "title": "Google Research blog: Introducing Groundsource"},
            {"rel": "pmtiles", "href": f"./{CID}.pmtiles", "type": "application/vnd.pmtiles",
             "title": pm_title, "pmtiles:layers": [gs.LAYER, gs.DENSITY_LAYER]},
            *nav_links(url, TITLE),
        ],
        "table:columns": table_columns(rep),
        "table:row_count": rep["rows"],
    }
    dump(cdir / "collection.json", coll)
    return coll


# --- READMEs -----------------------------------------------------------------
def table(rows: list[str], header: str) -> str:
    return header + "\n" + "\n".join(rows)


def collection_readme(coll: dict, rep: dict, up: dict) -> str:
    url = f"{PUBLIC}/{CID}/collection.json"
    data = f"{PUBLIC}/{CID}/{CID}.parquet"
    style_rows = "\n".join(f"| {a['title']}{' (default)' if 'default' in a['roles'] else ''} | "
                           f"{a['description']} |"
                           for k, a in coll["assets"].items() if k.startswith("style-"))
    years = " · ".join(f"{y}: {n:,}" for y, n in rep["years"])
    types = table([f"| `{t}` | {n:,} |" for t, n in rep["location_types"]],
                  "| `location_type` | Events |\n|---|---|")
    top = table([f"| `{c}` | {name} | {n:,} |" for c, name, n in rep["top_countries"]],
                "| `country_iso3` | Country | Events |\n|---|---|---|")
    cols = table([f"| `{c['name']}` | {c['type']} | {c['description']} |"
                  for c in coll["table:columns"]], "| Column | Type | Description |\n|---|---|---|")
    d = rep["duration_days"]
    f = up["file"]
    noiso = ", ".join(f"{n} ({c:,})" for n, c in rep["name_without_iso3"]) or "none"
    return f"""# {coll['title']}

{nav_line(url)}

{coll['description']}

## What the data shows

Each row says that news articles reported flooding at one named place over a run of days.
Google's pipeline (the [preprint]({gs.PAPER_URL}), section 2) collects articles where flooding
is the main subject, has Gemini decide whether an article reports an actual flood and extract
the dates and the flooded places, then takes each place's polygon from Google's WebRef entity
index, or from the Google Maps Geocoding API when no WebRef entity matched (section 2.3). Where
Maps has only a point, the point is buffered by 0.001°. Reports of the same place on the same or
consecutive days are merged into one event.

So the geometry is the boundary of the place named (a district, a town, a street, a park), not
the area under water. One storm gives many rows, one per place reported. The preprint calls
the dataset "entity-based rather than meteorology-based". There is no severity, depth or
damage field.

This version has **{rep['rows']:,} events**, with start dates from {rep['first_start']} to
{rep['last_start']}. Events per start year:

{years}

The rise over time follows the growth of digital news, not a measured rise in flooding. The
preprint says so for version 1 (section 4.2).

{types}

The 15 countries with the most events (`country_iso3`, derived by this mirror):

{top}

## Quickstart

DuckDB, straight from the bucket. Flood events in one country by year (Bangladesh, `BGD`):

```sql
INSTALL spatial; LOAD spatial;
SELECT substr(flood_start_date, 1, 4) AS year, count(*) AS events
FROM read_parquet('{data}')
WHERE country_iso3 = 'BGD'
GROUP BY year
ORDER BY year;
```

More recipes are in the [agent guide](AGENTS.md): events per country and year, a bounding-box
filter that reads only the matching row groups, and events in a date window.

## Files

| Asset | File |
|---|---|
| GeoParquet | [`{CID}.parquet`]({data}) |
| PMTiles | [`{CID}.pmtiles`]({PUBLIC}/{CID}/{CID}.pmtiles) |
| Original file | [`{f['key']}`]({f['url']}) on Zenodo, {f['size']:,} bytes, md5 `{f['md5']}` |

## Styles

| Style | What it shows |
|---|---|
{style_rows}

{DENSITY_NOTE.strip()}

## Uses

- Flash flood forecasting. The [Google Research blog]({gs.BLOG_URL}) presents Groundsource as
  the historical record behind Google's near-global urban flash flood forecasts, rolling out in
  Flood Hub, a field it says lacked "high-quality, global historical data for model training
  and validation". The preprint names "the training and evaluation of hydrological forecast
  models" first among the research areas that need flood records (section 1).
- A record of where floods were reported, for exposure and risk studies. The preprint suggests
  quantifying historical exposure (abstract). Join the polygons to population or assets, and
  keep the place-not-extent caveat below.
- A check on other flood catalogues. The preprint matches Groundsource against GDACS and the
  Dartmouth Flood Observatory (section 4.3); the same spatial and date overlap works for any
  event list.

Not suitable for:

- Flooded area or depth. The polygons are the places named in the news, not inundation.
- Trends in flood frequency. Counts rise with the volume of digital news (section 4.2), so a
  rising count is not evidence of more flooding without a correction for reporting.
- Comparing countries by raw counts. Recall differs by country with news coverage and language
  (section 4.3.2).
- Single-event accuracy without checking. About one in five events in Google's review of
  version 1 was wrong (section 4.1).

Mitigations, where a study needs them: compare a place or country with itself over a short
recent window rather than across decades or countries; count distinct days or grid cells rather
than rows, so one storm reported in many places counts once (the [agent guide](AGENTS.md) has
the query); and cross-check against an independent catalogue such as GDACS for severe events.

## Known limitations

- Precision. In version 1, Google's manual review of 400 random events found location and dates
  both correct for 60% ± 5%, and usable with small errors for another 22%. The other 18% were
  wrong: a "flood of emails", a town placed in the wrong state, or wrong dates ([preprint]({gs.PAPER_URL}),
  section 4.1). Google has not published a review of version 2. The preprint expects the errors
  to be correlated rather than random, for example geocoding errors around ambiguous place
  names.
- Coverage follows the news. The preprint found recall of 96% for GDACS floods in the United
  States but 39% in Papua New Guinea and 50% in Gabon, and lower recall for minor floods
  (section 4.3). Missing rows are not evidence of no flooding.
- Version 2 is not version 1. The preprint describes version 1 (Zenodo record
  [{gs.V1_RECORD}](https://doi.org/{gs.V1_DOI}) of {gs.V1_DATE}: 2.6 million records, columns
  `start_date` and `end_date`, events longer than seven days removed). This
  version has {rep['rows']:,} rows, new columns, and {d['over_7_days']:,} events longer than seven
  days (up to {d['max']}). The Zenodo record does not explain the change.
- Dates are text, as published. `earliest_publish_date` falls after `flood_end_date` for
  {rep['published_after_end']:,} events, so news can lag the flood by days.
- The country columns are this mirror's, from Natural Earth {gs.NE_VERSION} de facto boundaries
  and one point per geometry (Natural Earth's [disputed boundaries policy]({gs.NE_DISPUTED})).
  A place that straddles a border gets one country.
  `country_iso3` is NULL where Natural Earth has no ISO code: {noiso}.

## Schema

{cols}

## Provenance

- Source: [Zenodo record {up['record_id']}]({up['record_url']}) (DOI
  [{up['doi']}]({zenodo_doi_url(up)}), published {up['publication_date']}), file `{f['key']}`,
  {f['size']:,} bytes, md5 `{f['md5']}` (checked on download). Concept DOI for all versions:
  [{gs.CONCEPT_DOI}](https://doi.org/{gs.CONCEPT_DOI}).
- Conversion: [`tools/build_data.py`]({REPO}/blob/main/tools/build_data.py). The upstream columns
  are copied unchanged, and the build checks a hash over them. Then `gpio sort hilbert
  --add-bbox`, tippecanoe {' '.join(rep['tippecanoe'])} for the polygons, tippecanoe
  {' '.join(rep['tippecanoe_density'])} for the overview, and `tile-join` to combine them.
  Countries come from Natural Earth
  [1:10m Admin 0 Countries]({gs.NE_PAGE}) {gs.NE_VERSION} (public domain), sha256-pinned.
- Metadata regenerated: {up['synced']}. A weekly job asks Zenodo for the newest version and
  rebuilds when the record or the file's md5 changes ([`tools/sync.py`]({REPO}/blob/main/tools/sync.py)).

## License and citation

The data is CC BY 4.0 (Zenodo record licence, `cc-by-4.0`). Credit Google Research and cite the
dataset:

> {gs.citation(up)}

The method is described in the [preprint]({gs.PAPER_URL}) (EarthArXiv, unreviewed, CC BY 4.0).
The country columns use Natural Earth, which is in the public domain. The thumbnail's basemap is
the {BASEMAP_CREDIT}, under Esri's terms.
"""


def root(coll: dict, rep: dict, up: dict) -> None:
    url = f"{PUBLIC}/catalog.json"
    desc = ("Mirror of [Groundsource]({rec}), Google Research's open global dataset of flood "
            "events extracted from news articles with Gemini: {rows:,} events from {y0} to "
            "{y1}, each the polygon of a place news reports said was flooded, with start and "
            "end dates. One collection, as Hilbert-sorted GeoParquet with PMTiles and three "
            "derived country columns. CC BY 4.0. Start with the [agent guide](AGENTS.md)."
            ).format(rec=up["record_url"], rows=rep["rows"], y0=rep["first_start"][:4],
                     y1=rep["last_end"][:4])
    cat = {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": [SCHEMA],
        "id": gs.SLUG,
        "title": ROOT_TITLE,
        "description": desc,
        "license": gs.LICENSE_ID,
        "updated": up["synced"],
        "links": [
            {"rel": "root", "href": "./catalog.json", "type": "application/json",
             "title": ROOT_TITLE},
            {"rel": "self", "href": url, "type": "application/json", "title": ROOT_TITLE},
            {"rel": "describedby", "href": "./README.md", "type": "text/markdown",
             "title": "Catalog README"},
            {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown",
             "title": "Catalog agent guide"},
            {"rel": "icon", "href": "./_assets/icon.png", "type": "image/png",
             "title": "Flood waves under a news page (catalog icon, not a publisher logo)"},
            {"rel": "via", "href": up["record_url"], "type": "text/html",
             "title": f"Zenodo record {up['record_id']} (original source)"},
            {"rel": "license", "href": gs.LICENSE_URL, "type": "text/html",
             "title": gs.LICENSE_NAME},
            {"rel": "cite-as", "href": zenodo_doi_url(up), "type": "text/html",
             "title": f"Dataset DOI {up['doi']}"},
            {"rel": "child", "href": f"./{CID}/collection.json", "type": "application/json",
             "title": coll["title"]},
            *nav_links(url, ROOT_TITLE),
        ],
    }
    dump(CAT / "catalog.json", cat)
    readme = f"""# {ROOT_TITLE}

{nav_line(url)}

{desc}

## Collections

| Collection | Events | Docs |
|---|---|---|
| [{coll['title']}]({browser(f'{PUBLIC}/{CID}/collection.json')}) | {rep['rows']:,} | [README]({CID}/README.md) · [agent guide]({CID}/AGENTS.md) |

## The source

Google Research publishes Groundsource on Zenodo as one GeoParquet file per version. The concept
DOI [{gs.CONCEPT_DOI}](https://doi.org/{gs.CONCEPT_DOI}) resolves to the newest version. This
mirror carries record [{up['record_id']}]({up['record_url']}) of {up['publication_date']}. Earlier
versions stay on Zenodo under their own DOIs. Zenodo publishes no STAC for the record, so the
catalog has a `via` link to the record page and no `canonical` link. The method is in the
[preprint]({gs.PAPER_URL}), which describes version 1, and on the
[Google Research blog]({gs.BLOG_URL}).

## How this mirror stays current

A scheduled GitHub Actions workflow (`.github/workflows/sync.yml`, weekly) makes one request to
Zenodo, for the concept record's newest version, and compares the record id and the file's md5
with [`tools/upstream.json`]({REPO}/blob/main/tools/upstream.json). Nothing changes when they
match. When they differ, it downloads the new file, checks its md5, rebuilds the GeoParquet and
PMTiles, regenerates this metadata, uploads to Source Cooperative with the portolan-mirrors OIDC
role and commits the result. A changed licence, a second file or a changed schema stops the
run for a person to review.

## License and citation

CC BY 4.0, the licence on the Zenodo record. Cite the dataset:

> {gs.citation(up)}

The added country columns use Natural Earth (public domain). The thumbnail's basemap is the
{BASEMAP_CREDIT}, under Esri's terms.

## Contact

The mirror is maintained in [{REPO.removeprefix('https://github.com/')}]({REPO}). Report a problem
in its [issue tracker]({REPO}/issues), or write to {CONTACT}. Questions about the data itself go to
the Groundsource authors through the [Zenodo record]({up['record_url']}).
"""
    write_text(CAT / "README.md", readme)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data-dir", type=Path)
    args = ap.parse_args()
    rep = json.loads((ROOT / "tools" / "build_report.json").read_text())
    up = json.loads((ROOT / "tools" / "upstream.json").read_text())
    if rep["record_id"] != up["record_id"]:
        raise SystemExit(f"tools/build_report.json was built from record {rep['record_id']}, "
                         f"tools/upstream.json records {up['record_id']}; rebuild first")
    coll = collection(rep, up, args.data_dir)
    write_text(CAT / CID / "README.md", collection_readme(coll, rep, up))
    root(coll, rep, up)
    print("catalog written")


if __name__ == "__main__":
    main()
