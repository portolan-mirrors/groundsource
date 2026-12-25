# Groundsource: flood events from news (Google Research)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/groundsource/catalog.json) · [Source repository](https://github.com/portolan-mirrors/groundsource) · [Report a problem](https://github.com/portolan-mirrors/groundsource/issues) · [Hosting repository](https://source.coop/portolan-mirrors/groundsource)

Mirror of [Groundsource](https://zenodo.org/records/24553440), Google Research's open global dataset of flood events extracted from news articles with Gemini: 795,880 events from 2000 to 2026, each the polygon of a place news reports said was flooded, with start and end dates. One collection, as Hilbert-sorted GeoParquet with PMTiles and three derived country columns. CC BY 4.0. Start with the [agent guide](AGENTS.md).

## Collections

| Collection | Events | Docs |
|---|---|---|
| [Groundsource flood events](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/groundsource/flood-events/collection.json) | 795,880 | [README](flood-events/README.md) · [agent guide](flood-events/AGENTS.md) |

## The source

Google Research publishes Groundsource on Zenodo as one GeoParquet file per version. The concept
DOI [10.5281/zenodo.18647053](https://doi.org/10.5281/zenodo.18647053) resolves to the newest version. This
mirror carries record [24553440](https://zenodo.org/records/24553440) of 2026-11-26. Earlier
versions stay on Zenodo under their own DOIs. Zenodo publishes no STAC for the record, so the
catalog has a `via` link to the record page and no `canonical` link. The method is in the
[preprint](https://doi.org/10.31223/X5RR2K), which describes version 1, and on the
[Google Research blog](https://research.google/blog/introducing-groundsource-turning-news-reports-into-data-with-gemini/).

## How this mirror stays current

A scheduled GitHub Actions workflow (`.github/workflows/sync.yml`, weekly) makes one request to
Zenodo, for the concept record's newest version, and compares the record id and the file's md5
with [`tools/upstream.json`](https://github.com/portolan-mirrors/groundsource/blob/main/tools/upstream.json). Nothing changes when they
match. When they differ, it downloads the new file, checks its md5, rebuilds the GeoParquet and
PMTiles, regenerates this metadata, uploads to Source Cooperative with the portolan-mirrors OIDC
role and commits the result. A changed licence, a second file or a changed schema stops the
run for a person to review.

## License and citation

CC BY 4.0, the licence on the Zenodo record. Cite the dataset:

> Mayo, Zlydenko et al. (2026). Groundsource: A Dataset of Flood Events from News [Data set]. Zenodo. https://doi.org/10.5281/zenodo.24553440

The added country columns use Natural Earth (public domain). The thumbnail's basemap is the
Esri World Light Gray Base basemap: Esri, HERE, Garmin, (c) OpenStreetMap contributors, and the GIS user community, under Esri's terms.

## Contact

The mirror is maintained in [portolan-mirrors/groundsource](https://github.com/portolan-mirrors/groundsource). Report a problem
in its [issue tracker](https://github.com/portolan-mirrors/groundsource/issues), or write to nissim@radiant.earth. Questions about the data itself go to
the Groundsource authors through the [Zenodo record](https://zenodo.org/records/24553440).
