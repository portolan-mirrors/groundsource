# Groundsource flood events

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/groundsource/flood-events/collection.json) · [Source repository](https://github.com/portolan-mirrors/groundsource) · [Report a problem](https://github.com/portolan-mirrors/groundsource/issues) · [Hosting repository](https://source.coop/portolan-mirrors/groundsource)

Groundsource version 2, Google Research's global record of **795,880 flood events** from 2000 to 2026, extracted from news articles with Gemini and mapped to the boundary of each place the news named ([Zenodo record](https://zenodo.org/records/24553440), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). One row is one place flooded over a run of days, so one storm gives many rows. The parquet is Google's file with every value unchanged, plus a bbox column, Hilbert order and three country columns this mirror derived from Natural Earth; PMTiles draw it in the data browser. Coverage follows digital news: it grows sharply after 2010 and is thin where news is sparse or in unsupported languages. Read the [agent guide](AGENTS.md) before you count events.

## What the data shows

Each row says that news articles reported flooding at one named place over a run of days.
Google's pipeline (the [preprint](https://doi.org/10.31223/X5RR2K), section 2) collects articles where flooding
is the main subject, has Gemini decide whether an article reports an actual flood and extract
the dates and the flooded places, then takes each place's polygon from Google's WebRef entity
index, or from the Google Maps Geocoding API when no WebRef entity matched (section 2.3). Where
Maps has only a point, the point is buffered by 0.001°. Reports of the same place on the same or
consecutive days are merged into one event.

So the geometry is the boundary of the place named (a district, a town, a street, a park), not
the area under water. One storm gives many rows, one per place reported. The preprint calls
the dataset "entity-based rather than meteorology-based". There is no severity, depth or
damage field.

This version has **795,880 events**, with start dates from 2000-01-30 to
2026-08-01. Events per start year:

2000: 116 · 2001: 102 · 2002: 359 · 2003: 101 · 2004: 249 · 2005: 461 · 2006: 490 · 2007: 1,239 · 2008: 1,773 · 2009: 2,987 · 2010: 7,563 · 2011: 5,374 · 2012: 7,173 · 2013: 13,249 · 2014: 19,489 · 2015: 16,645 · 2016: 25,254 · 2017: 29,619 · 2018: 40,669 · 2019: 44,846 · 2020: 53,826 · 2021: 62,619 · 2022: 69,365 · 2023: 83,417 · 2024: 120,522 · 2025: 123,442 · 2026: 64,931

The rise over time follows the growth of digital news, not a measured rise in flooding. The
preprint says so for version 1 (section 4.2).

| `location_type` | Events |
|---|---|
| `LOCALITY` | 406,881 |
| `SUBLOCALITY` | 105,124 |
| `ADMIN_AREA4` | 84,956 |
| `ADMIN_AREA2` | 62,961 |
| `ADMIN_AREA3` | 54,693 |
| `POINT_OF_INTEREST` | 40,201 |
| `ROUTE` | 19,076 |
| `CRITICAL_FACILITY` | 4,807 |
| `WATER_BODY` | 3,593 |
| `NATURAL_FEATURE` | 3,392 |
| `PARK` | 3,251 |
| `ADMIN_AREA5` | 2,562 |
| `ISLAND` | 2,075 |
| `TRANSPORT_INFRASTRUCTURE` | 1,570 |
| `WATER_INFRASTRUCTURE` | 495 |
| `TRAIL` | 243 |

The 15 countries with the most events (`country_iso3`, derived by this mirror):

| `country_iso3` | Country | Events |
|---|---|---|
| `IDN` | Indonesia | 130,730 |
| `IND` | India | 93,152 |
| `USA` | United States of America | 53,786 |
| `ITA` | Italy | 35,879 |
| `BRA` | Brazil | 35,793 |
| `MEX` | Mexico | 28,280 |
| `THA` | Thailand | 27,300 |
| `ESP` | Spain | 25,464 |
| `GBR` | United Kingdom | 20,483 |
| `FRA` | France | 19,383 |
| `TUR` | Turkey | 19,337 |
| `CHN` | China | 17,924 |
| `KOR` | South Korea | 14,864 |
| `RUS` | Russia | 14,120 |
| `MYS` | Malaysia | 13,475 |

## Quickstart

DuckDB, straight from the bucket. Flood events in one country by year (Bangladesh, `BGD`):

```sql
INSTALL spatial; LOAD spatial;
SELECT substr(flood_start_date, 1, 4) AS year, count(*) AS events
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE country_iso3 = 'BGD'
GROUP BY year
ORDER BY year;
```

More recipes are in the [agent guide](AGENTS.md): events per country and year, a bounding-box
filter that reads only the matching row groups, and events in a date window.

## Files

| Asset | File |
|---|---|
| GeoParquet | [`flood-events.parquet`](https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet) |
| PMTiles | [`flood-events.pmtiles`](https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.pmtiles) |
| Original file | [`groundsource.parquet`](https://zenodo.org/api/records/24553440/files/groundsource.parquet/content) on Zenodo, 438,367,476 bytes, md5 `abd508a8a061b2947a8754c1bde613f4` |

## Styles

| Style | What it shows |
|---|---|
| Flood events by start year (default) | Year the flood started (`start_year`, from `flood_start_date`), from pale for 2000 to 2009 to dark for 2026. Newer events draw on top. The bins widen into the past because older years hold few events: 2000 to 2009, 2010 to 2014, 2015 to 2017, 2018 to 2019, 2020 to 2021, 2022 to 2023, 2024, 2025, 2026. Below zoom 7: the event-density overview. |
| Flood events by kind of place | Kind of place the news named (`location_type`): purples for administrative areas, oranges for localities, greens and blues for natural features and water, greys for routes and transport, pinks for facilities and points of interest. Below zoom 7: the event-density overview. |
| Flood events by reported duration | Reported duration in days (`duration_days` = `flood_end_date` - `flood_start_date` + 1): 1 day, 2 days, 3 to 4, 5 to 7, 8 to 14, 15 or more. Darker is longer. Below zoom 7: the event-density overview. |

Below zoom 7 every style shows the overview instead: events per 0.5° cell (`event_density` layer, by each geometry's point on surface), in purples: 1, 2 to 9, 10 to 49, 50 to 199, 200 to 999, 1,000 or more.

## Uses

- Flash flood forecasting. The [Google Research blog](https://research.google/blog/introducing-groundsource-turning-news-reports-into-data-with-gemini/) presents Groundsource as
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
  wrong: a "flood of emails", a town placed in the wrong state, or wrong dates ([preprint](https://doi.org/10.31223/X5RR2K),
  section 4.1). Google has not published a review of version 2. The preprint expects the errors
  to be correlated rather than random, for example geocoding errors around ambiguous place
  names.
- Coverage follows the news. The preprint found recall of 96% for GDACS floods in the United
  States but 39% in Papua New Guinea and 50% in Gabon, and lower recall for minor floods
  (section 4.3). Missing rows are not evidence of no flooding.
- Version 2 is not version 1. The preprint describes version 1 (Zenodo record
  [18647054](https://doi.org/10.5281/zenodo.18647054) of 2026-02-15: 2.6 million records, columns
  `start_date` and `end_date`, events longer than seven days removed). This
  version has 795,880 rows, new columns, and 32,659 events longer than seven
  days (up to 30). The Zenodo record does not explain the change.
- Dates are text, as published. `earliest_publish_date` falls after `flood_end_date` for
  90,766 events, so news can lag the flood by days.
- The country columns are this mirror's, from Natural Earth v5.1.2 de facto boundaries
  and one point per geometry (Natural Earth's [disputed boundaries policy](https://www.naturalearthdata.com/about/disputed-boundaries-policy/)).
  A place that straddles a border gets one country.
  `country_iso3` is NULL where Natural Earth has no ISO code: Kosovo (417), N. Cyprus (115), Cyprus U.N. Buffer Zone (41), Somaliland (16), Dhekelia (8), Akrotiri (4).

## Schema

| Column | Type | Description |
|---|---|---|
| `uuid` | string | Zenodo: "Unique identifier for each event record." A UUID string; unique in this version (the build checks it). Not documented as stable across versions. |
| `flood_start_date` | string | Zenodo: "Start date of the detected flood event (YYYY-MM-DD)." Stored as text, as upstream; cast with `flood_start_date::DATE`. Range in this version: 2000-01-30 to 2026-08-01. |
| `flood_end_date` | string | Zenodo: "End date of the detected flood event (YYYY-MM-DD); identical to flood_start_date for single-day events." Text. 254,901 events are single-day; the longest spans 30 days (inclusive). |
| `geometry` | binary | Zenodo: "Spatial boundary of the reported location (simplified administrative or feature polygon, buffered polyline, or 0.001°-buffered point)." WKB Polygon or MultiPolygon in OGC:CRS84 (WGS 84 longitude, latitude), as upstream. It is the boundary of the place the news named, not a mapped flood extent. |
| `area_km2` | float64 | Zenodo: "Geodesic area of the reported location geometry on the WGS 84 ellipsoid in square kilometers." Median 7.20 km², maximum 4,955 km². |
| `english_location_name` | string | Zenodo: "English or Latin-script name of the mapped geographic entity." Not unique: the same place recurs in many events. |
| `location_type` | string | Zenodo: "Geographic feature category of the mapped entity", one of 16 values (ADMIN_AREA2 to ADMIN_AREA5, LOCALITY, SUBLOCALITY, ISLAND, WATER_BODY, NATURAL_FEATURE, ROUTE, TRAIL, POINT_OF_INTEREST, PARK, WATER_INFRASTRUCTURE, TRANSPORT_INFRASTRUCTURE, CRITICAL_FACILITY). Zenodo lists the values but does not define them, and gives no level numbering (no ADMIN_AREA1 occurs). Counts are in the README. |
| `earliest_publish_date` | string | Zenodo: "Earliest localized publication date (YYYY-MM-DD) among the corroborating news articles." Text. Never before `flood_start_date`; after `flood_end_date` for 90,766 events. |
| `latest_publish_date` | string | Zenodo: "Latest localized publication date (YYYY-MM-DD) among the corroborating news articles." Text. |
| `country_iso3` | string | Added by this mirror, not by Google. ISO 3166-1 alpha-3 code of the Natural Earth 1:10m Admin 0 v5.1.2 country (`ISO_A3_EH`) that contains the geometry's `ST_PointOnSurface`, or the nearest one within 0.5° when none contains it. NULL where Natural Earth has no ISO code (Kosovo, Somaliland, N. Cyprus and other disputed or special areas: `country_name` is still set) or no country is near. De facto boundaries, not a legal statement. |
| `country_name` | string | Added by this mirror. Natural Earth `NAME` of the same country. |
| `country_match` | string | Added by this mirror. How the country was assigned: `within` (the point is inside the country polygon), `nearest` (the closest country within 0.5°), or NULL (none). Counts: `within` 784,137, `nearest` 11,726, NULL 17. |
| `bbox` | struct | Added by this mirror. The geometry's bounding box (xmin, ymin, xmax, ymax), the GeoParquet 1.1 covering column, for fast spatial filters. |

## Provenance

- Source: [Zenodo record 24553440](https://zenodo.org/records/24553440) (DOI
  [10.5281/zenodo.24553440](https://doi.org/10.5281/zenodo.24553440), published 2026-11-26), file `groundsource.parquet`,
  438,367,476 bytes, md5 `abd508a8a061b2947a8754c1bde613f4` (checked on download). Concept DOI for all versions:
  [10.5281/zenodo.18647053](https://doi.org/10.5281/zenodo.18647053).
- Conversion: [`tools/build_data.py`](https://github.com/portolan-mirrors/groundsource/blob/main/tools/build_data.py). The upstream columns
  are copied unchanged, and the build checks a hash over them. Then `gpio sort hilbert
  --add-bbox`, tippecanoe -Z0 -z12 --drop-densest-as-needed --extend-zooms-if-still-dropping --order-by=start_year --simplification=4 --no-tile-stats for the polygons, tippecanoe
  -Z0 -z7 --no-feature-limit --no-tile-size-limit --no-simplification --no-tile-stats for the overview, and `tile-join` to combine them.
  Countries come from Natural Earth
  [1:10m Admin 0 Countries](https://www.naturalearthdata.com/downloads/10m-cultural-vectors/10m-admin-0-countries/) v5.1.2 (public domain), sha256-pinned.
- Metadata regenerated: 2026-12-25T08:38:28Z. A weekly job asks Zenodo for the newest version and
  rebuilds when the record or the file's md5 changes ([`tools/sync.py`](https://github.com/portolan-mirrors/groundsource/blob/main/tools/sync.py)).

## License and citation

The data is CC BY 4.0 (Zenodo record licence, `cc-by-4.0`). Credit Google Research and cite the
dataset:

> Mayo, Zlydenko et al. (2026). Groundsource: A Dataset of Flood Events from News [Data set]. Zenodo. https://doi.org/10.5281/zenodo.24553440

The method is described in the [preprint](https://doi.org/10.31223/X5RR2K) (EarthArXiv, unreviewed, CC BY 4.0).
The country columns use Natural Earth, which is in the public domain. The thumbnail's basemap is
the Esri World Light Gray Base basemap: Esri, HERE, Garmin, (c) OpenStreetMap contributors, and the GIS user community, under Esri's terms.
