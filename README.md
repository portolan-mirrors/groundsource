# Groundsource flood events, a Portolan mirror

A git-backed [Portolan](https://github.com/portolan-sdi) catalog of
[Groundsource](https://zenodo.org/records/24553440), Google Research's global dataset of flood
events extracted from news articles with Gemini. It is published on Source Cooperative:

- Catalog: <https://data.source.coop/portolan-mirrors/groundsource/catalog.json>
- Data browser: <https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/groundsource/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/groundsource>

The catalog's own [README](catalog/README.md) and [agent guide](catalog/AGENTS.md) describe the
data. The collection's [README](catalog/flood-events/README.md) lists every column, and its
[agent guide](catalog/flood-events/AGENTS.md) has queries that run.

## What is here

- `catalog/`: the published STAC metadata, styles, thumbnail and docs (published 1:1).
- `tools/`: the build (`build_data.py`), the metadata generator (`make_catalog.py`), the
  thumbnail renderer, the Zenodo sync (`sync.py`) and the uploaders.
- `tests/`: the gates CI runs on every change.
- `.github/workflows/`: CI, publish on merge, the weekly sync and the weekly docs check.

## How this mirror stays current

`.github/workflows/sync.yml` runs weekly. It makes one request to Zenodo, for the newest version
of the concept record [10.5281/zenodo.18647053](https://doi.org/10.5281/zenodo.18647053), and
compares the record id and the file's md5 with `tools/upstream.json`. When they match, it stops.
When they differ, it downloads the file, checks the md5, rebuilds the GeoParquet and PMTiles,
regenerates the metadata, runs the gates, uploads with the portolan-mirrors org OIDC role (no
secrets) and commits the result. A changed licence, an extra file or a changed schema stops the
run and opens an issue.

## Licence

The data and this catalog's metadata are CC BY 4.0, from the Zenodo record. Credit Google Research
and cite the dataset DOI. The code is Apache-2.0 ([LICENSE](LICENSE)).

## Contact

Open an [issue](https://github.com/portolan-mirrors/groundsource/issues) or write to
nissim@radiant.earth.
