# railnet

A web map of Japan's railway tracks, coloured by network: each network is a set of
tracks that are physically connected. What counts as a connection (one gauge or
dual-gauge track, suspended sections, freight lines, sidings, tram lines) is chosen by
the viewer with rule switches, and the networks are computed in the browser.

The track data comes from [OpenStreetMap](https://www.openstreetmap.org/copyright),
corrected by a reviewed overrides file in which every entry cites its source.

## Status

Under construction. The repository holds the development tooling, the approved design
(owner approval 2026-12-09 13:44 UTC (22:44 JST)), the data pipeline (`pipeline/`)
and the web app ([web](docs/web.md)), both tested on synthetic fixtures only. The
deployment to `railnet.takuk.me` is wired ([delivery](docs/delivery.md#deployment)) but
has not run: it waits for the Cloudflare credentials and a first data build. Nothing is
deployed.

## Documentation

- [Documentation index](docs/README.md)
- [Connectivity model and graph format](docs/connectivity.md)
- [Data sources and licences](docs/data.md)
- [Development](docs/development.md)
- [Web app](docs/web.md)
- [Delivery](docs/delivery.md)
- [Agent instructions](AGENTS.md)

## Licence

The code is under the [MIT License](LICENSE). The generated tiles and connectivity
graph are derived from OpenStreetMap and are published under the
[Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/), together
with `data/overrides.yaml`. Map data © OpenStreetMap contributors.
