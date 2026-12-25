# Groundsource catalog: agent guide

This catalog mirrors [Groundsource](https://zenodo.org/records/24553440), Google Research's
global dataset of flood events extracted from news articles. It has one collection:

| Collection | What it is | Guide |
|---|---|---|
| `flood-events` | One row per place news reported flooded over a run of days, with the place's polygon | [flood-events/AGENTS.md](flood-events/AGENTS.md) |

Read the collection guide before you query. The points that most change an answer:

- A row is a place, not a storm. One flood reported in 40 towns is 40 rows. Count rows as
  "reported flooded places", and do not call them floods.
- The geometry is the boundary of the named place (a district, a town, a street buffered to a
  polygon), not a mapped flood extent. Do not sum areas as flooded area.
- Coverage follows digital news. Counts rise steeply over time and vary by country with media
  coverage. A trend or a country ranking measures reporting as much as flooding.
- `country_iso3`, `country_name` and `country_match` are added by this mirror from Natural Earth.
  Google did not publish them.

Files, all in the bucket under <https://data.source.coop/portolan-mirrors/groundsource/>:

- `flood-events/flood-events.parquet`: GeoParquet 1.1, read straight from the URL
  with DuckDB, GeoPandas or any GeoParquet reader.
- `flood-events/flood-events.pmtiles`: vector tiles for maps: the event polygons, and an
  overview layer of events per 0.5° cell for the world view.

The licence is in each document's `license` field; cite the DOI in the collection's
`sci:citation`. The
mirror's repository is <https://github.com/portolan-mirrors/groundsource>.
