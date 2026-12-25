# Groundsource flood events: agent guide

One GeoParquet file, one row per flood event as Google Research defines it: a place that news
articles reported flooded, over a run of consecutive days. Read the sections below before you
count anything.

- Data: `https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet`
  (GeoParquet 1.1, Hilbert-sorted, 16,384-row groups, `bbox` covering column)
- Tiles: `https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.pmtiles`
  (layers `flood_events` and `event_density`)
- Source: Zenodo record [24553440](https://zenodo.org/records/24553440), file
  `groundsource.parquet`, CC BY 4.0. Method: the [preprint](https://doi.org/10.31223/X5RR2K),
  which describes version 1.

## What a row is

The preprint (section 2.4) says Google groups the extracted reports "by their unique geographic
location identifiers", and concatenates reports of the same location on the same or consecutive
days into one event. It calls the dataset "entity-based rather than meteorology-based": one
storm that floods many places gives one row per place. So:

- Count rows as reported flooded places (place-events), not as floods.
- The same place recurs across years. `english_location_name` is not an id, and two places can
  share a name.
- `geometry` is the boundary of the place the news named. The preprint (section 2.3) describes a
  Google Maps polygon, or a point buffered by 0.001° where Maps has no polygon. It is not a flood
  extent, so do not sum `area_km2` as flooded area.

`location_type` says what kind of place it is (the Zenodo record lists the 16 values). The two
most common are `LOCALITY` and `SUBLOCALITY`:

<!-- claim-check: /* pinned: 24553440 */ SELECT location_type FROM (SELECT location_type, row_number() OVER (ORDER BY count(*) DESC) AS r FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet') GROUP BY 1) WHERE (r = 1 AND location_type <> 'LOCALITY') OR (r = 2 AND location_type <> 'SUBLOCALITY') -->

```sql
SELECT location_type, count(*) AS events
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
GROUP BY 1
ORDER BY 2 DESC;
```

## Columns and types

The nine upstream columns are Google's, with values unchanged. Their descriptions in
`collection.json` (`table:columns`) quote the Zenodo record. Points that affect a query:

- The four date columns are text (`YYYY-MM-DD`). Cast with `::DATE`, or compare as strings,
  which sorts correctly in that format.
- `flood_end_date` equals `flood_start_date` for a single-day event. A duration in days is
  `flood_end_date::DATE - flood_start_date::DATE + 1`.
- The end date is never before the start date, and the earliest article is never before the
  start date.

<!-- claim-check: SELECT uuid FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet') WHERE flood_end_date < flood_start_date OR earliest_publish_date < flood_start_date OR latest_publish_date < earliest_publish_date LIMIT 1 -->

This returns 0:

```sql
SELECT count(*) AS bad_dates
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE flood_end_date < flood_start_date OR earliest_publish_date < flood_start_date;
```

- `uuid` is unique in this version.

<!-- claim-check: SELECT uuid FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet') GROUP BY uuid HAVING count(*) > 1 LIMIT 1 -->

- The CRS is OGC:CRS84 (longitude, latitude in degrees). DuckDB's spatial functions read it
  directly. For a planar area or a buffer in metres, project first; for geodesic area use
  `area_km2`, which Google computed on the WGS 84 ellipsoid.

## The country columns (added by this mirror)

Google did not publish a country field. This mirror added three, so that per-country counts are
one `GROUP BY`:

- `country_iso3`: ISO 3166-1 alpha-3, from Natural Earth 1:10m Admin 0 Countries v5.1.2
  (`ISO_A3_EH`), for the country containing `ST_PointOnSurface(geometry)`.
- `country_match`: `within` when that point is inside a country polygon, `nearest` when it is
  not (a coast, a lake, a river mouth) and a country lies within 0.5°, NULL otherwise.
- `country_name`: Natural Earth's `NAME`. It is set where `country_iso3` is NULL because Natural
  Earth has no ISO code there (Kosovo, N. Cyprus, Somaliland and a few small areas).

Natural Earth draws de facto boundaries ([its policy](https://www.naturalearthdata.com/about/disputed-boundaries-policy/)). A place that spans a border gets the country of its one
point. For an official boundary set, join `geometry` to your own boundaries instead.

## Recipes

Tested with DuckDB 2.0.1 (Python), with `INSTALL spatial; LOAD spatial;` for the spatial one.
Each reads the file straight from the bucket. The file is in Hilbert order, so nearby rows share
row groups and a `bbox` filter can skip most of them (`gpio check all` estimates that a typical
spatial query reads 6% of the bytes).

Events in one country by year (Bangladesh):

```sql
SELECT substr(flood_start_date, 1, 4) AS year, count(*) AS events
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE country_iso3 = 'BGD'
GROUP BY year
ORDER BY year;
```

Events per country and year, as a long table (the issue's "events per country and year"):

```sql
SELECT country_iso3, any_value(country_name) AS country,
       substr(flood_start_date, 1, 4) AS year, count(*) AS events
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE country_iso3 IS NOT NULL
GROUP BY country_iso3, year
ORDER BY country_iso3, year;
```

Events in a bounding box (Jakarta and surroundings), using the `bbox` column:

```sql
SELECT flood_start_date, flood_end_date, english_location_name, location_type, area_km2
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE bbox.xmin <= 107.0 AND bbox.xmax >= 106.6 AND bbox.ymin <= -6.0 AND bbox.ymax >= -6.4
  AND flood_start_date >= '2020-01-01' AND flood_start_date < '2020-01-08'
ORDER BY flood_start_date, english_location_name;
```

Events active in a date window (any overlap with 26 to 30 September 2024) in one country:

```sql
SELECT english_location_name, location_type, flood_start_date, flood_end_date
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE country_iso3 = 'NPL'
  AND flood_start_date <= '2024-09-30' AND flood_end_date >= '2024-09-26'
ORDER BY flood_start_date, english_location_name;
```

Days with at least one reported flooded place, per year, in one country. This counts days rather
than places, so a storm reported in many towns counts once a day:

```sql
WITH d AS (
  SELECT DISTINCT unnest(generate_series(flood_start_date::DATE, flood_end_date::DATE,
                                         INTERVAL 1 DAY)) AS day
  FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
  WHERE country_iso3 = 'ITA'
)
SELECT year(day) AS year, count(*) AS flood_days
FROM d
GROUP BY 1
ORDER BY 1;
```

Events whose polygon intersects an area you draw (here a box around Valencia, Spain, in the
floods of late October 2024):

```sql
INSTALL spatial; LOAD spatial;
SELECT english_location_name, flood_start_date, flood_end_date, round(area_km2, 2) AS area_km2
FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')
WHERE bbox.xmin <= -0.2 AND bbox.xmax >= -0.6 AND bbox.ymin <= 39.6 AND bbox.ymax >= 39.3
  AND ST_Intersects(geometry, ST_MakeEnvelope(-0.6, 39.3, -0.2, 39.6))
  AND flood_start_date BETWEEN '2024-10-28' AND '2024-11-05'
ORDER BY flood_start_date, english_location_name;
```

## Biases to state when you report results

From the preprint (version 1; Google has not published an evaluation of version 2):

- Precision: in a manual review of 400 random events, 60% ± 5% had location and dates both
  correct, 22% more were "Approximate" or "Partial", and 18% were "Wrong" (section 4.1). The
  preprint expects the errors to be correlated, not random: geocoding can concentrate errors in
  some regions or languages, and ambiguous place names were a common failure.
- Recency: the preprint attributes the growth over time to the growth of digitized news
  (section 4.2). This version's counts grow too:

<!-- claim-check: /* pinned: 24553440 */ SELECT 1 FROM (SELECT count(*) FILTER (WHERE flood_start_date < '2010-01-01') AS early, count(*) FILTER (WHERE flood_start_date >= '2020-01-01' AND flood_start_date < '2026-01-01') AS late, count(*) AS n FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')) WHERE NOT (early < 0.02 * n AND late > 0.6 * n) -->

  under 2% of events start before 2010, and over 60% start from 2020 to 2025.
- Geography: recall against GDACS was 96% in the United States, 39% in Papua New Guinea and 50%
  in Gabon (section 4.3.2). A country's count reflects its news coverage.
- Severity: recall rises with severity, 82% for GDACS green alerts and 99% for orange and red
  (section 4.3.3).

Version 2 differs from the version the preprint describes. Version 1 removed events longer than
seven days (section 2.4); this version keeps them:

<!-- claim-check: /* pinned: 24553440 */ SELECT 1 FROM (SELECT count(*) FILTER (WHERE flood_end_date::DATE - flood_start_date::DATE + 1 > 7) AS n, max(flood_end_date::DATE - flood_start_date::DATE + 1) AS m FROM read_parquet('https://data.source.coop/portolan-mirrors/groundsource/flood-events/flood-events.parquet')) WHERE NOT (n > 20000 AND m = 30) -->

over 20,000 events run longer than seven days, up to 30. The Zenodo record gives no reason for
the change, nor for the drop from 2.6 million records (preprint, section 3) to under 800,000.

## Tiles and styles

The PMTiles hold two layers. `flood_events` has the polygons with `uuid`, the two flood dates,
`location_type`, `english_location_name`, `area_km2`, `country_iso3`, and two numbers for the
styles: `start_year` and `duration_days` (inclusive). It is built with tippecanoe at zoom 0 to
12; at low zooms tippecanoe drops the densest small polygons from crowded tiles, so those zooms
under-draw dense areas. `event_density` is the overview for zoom 0 to 7: one 0.5° square per
cell with `events`, the count of events whose `ST_PointOnSurface` falls in it, complete at every
zoom. Every style draws the overview below zoom 7 and the polygons from zoom 7. The default
style colours polygons by start year; the others colour them by `location_type` and by
duration.

## How the file was made

`tools/build_data.py` in the [repository](https://github.com/portolan-mirrors/groundsource): it
checks Zenodo's md5, runs `gpio sort hilbert --add-bbox` on Zenodo's file, appends the country
columns with pyarrow, checks that a hash over the nine upstream columns is unchanged, and runs
`gpio check all`.
