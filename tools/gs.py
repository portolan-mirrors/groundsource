"""Facts about the upstream dataset and the country lookup, shared by the tools.

Every string here is quoted from, or points at, its source:
- the Zenodo record (https://zenodo.org/records/24553440, API at /api/records/24553440);
- the EarthArXiv preprint (https://doi.org/10.31223/X5RR2K), which describes version 1;
- Natural Earth 1:10m Admin 0 Countries, v5.1.2 (public domain).
"""
from __future__ import annotations

SLUG = "groundsource"
COLLECTION = "flood-events"
LAYER = "flood_events"
# The overview layer in the same PMTiles: events per grid cell, drawn below
# DENSITY_MAXZOOM, where the polygons take over.
DENSITY_LAYER = "event_density"
DENSITY_CELL_DEG = 0.5
DENSITY_MAXZOOM = 7
# Rows per GeoParquet row group. Smaller than gpio's 49,152 default: gpio 1.8.0
# measures the written file's geometry stats inside a fixed 256 MB DuckDB
# limit, which these polygons overflow at the default size (a gpio bug).
ROW_GROUP = 16384

# Zenodo. The concept record groups every version; its "latest" endpoint is
# the one request the weekly probe makes.
ZENODO_API = "https://zenodo.org/api/records"
CONCEPT_RECID = "18647053"
CONCEPT_DOI = "10.5281/zenodo.18647053"
FILE_KEY_HINT = ".parquet"
# Version 1, the version the preprint describes (Zenodo versions listing):
# record 18647054, 2026-02-15, file groundsource_2026.parquet.
V1_RECORD = "18647054"
V1_DOI = "10.5281/zenodo.18647054"
V1_DATE = "2026-02-15"
USER_AGENT = "portolan-mirror-sync/1.0 (+https://github.com/portolan-mirrors/groundsource)"

LICENSE_ID = "CC-BY-4.0"
LICENSE_NAME = "Creative Commons Attribution 4.0 International (CC BY 4.0)"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"

PAPER_DOI = "10.31223/X5RR2K"
PAPER_URL = "https://doi.org/10.31223/X5RR2K"
PAPER_TITLE = "Groundsource: A Dataset of Flood Events from News (EarthArXiv preprint, version 1)"
BLOG_URL = ("https://research.google/blog/"
            "introducing-groundsource-turning-news-reports-into-data-with-gemini/")
PRODUCER = "Google Research"
ATTRIBUTION = "Groundsource, Google Research (Mayo, Zlydenko et al.), CC BY 4.0"

# Natural Earth, for the derived country columns. Pinned to a tag and a hash
# so a rebuild assigns the same countries.
NE_VERSION = "v5.1.2"
NE_URL = ("https://raw.githubusercontent.com/nvkelso/natural-earth-vector/"
          f"{NE_VERSION}/geojson/ne_10m_admin_0_countries.geojson")
NE_SHA256 = "239eec57ac17f100a11e2536cffc56752c318b50ae765b0918ff7aab4ce8f255"
NE_PAGE = "https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-countries/"
NE_TERMS = "https://www.naturalearthdata.com/about/terms-of-use/"
NE_DISPUTED = "https://www.naturalearthdata.com/about/disputed-boundaries-policy/"
# A point that falls in no country polygon (a coast, a lake, a river mouth)
# takes the nearest country within this many degrees, else stays NULL.
NEAREST_MAX_DEG = 0.5

# The upstream columns, in file order, as the Zenodo description lists them.
UPSTREAM_COLUMNS = ["uuid", "flood_start_date", "flood_end_date", "geometry", "area_km2",
                    "english_location_name", "location_type", "earliest_publish_date",
                    "latest_publish_date"]
ADDED_COLUMNS = ["country_iso3", "country_name", "country_match", "bbox"]

# location_type values, in the Zenodo description's order.
LOCATION_TYPES = ["ADMIN_AREA2", "ADMIN_AREA3", "ADMIN_AREA4", "ADMIN_AREA5", "LOCALITY",
                  "SUBLOCALITY", "ISLAND", "WATER_BODY", "NATURAL_FEATURE", "ROUTE", "TRAIL",
                  "POINT_OF_INTEREST", "PARK", "WATER_INFRASTRUCTURE",
                  "TRANSPORT_INFRASTRUCTURE", "CRITICAL_FACILITY"]


def citation(record: dict) -> str:
    """The dataset citation built from the Zenodo record's own fields."""
    names = [c.split(",")[0].strip() for c in record["creators"]]
    authors = ", ".join(names[:2]) + (" et al." if len(names) > 2 else "")
    year = record["publication_date"][:4]
    return (f"{authors} ({year}). {record['title']} [Data set]. Zenodo. "
            f"https://doi.org/{record['doi']}")
