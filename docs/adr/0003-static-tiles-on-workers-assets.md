# ADR 0003: Static vector tiles served as Cloudflare Workers static assets

Status: accepted (owner approved 2026-12-09 13:44 UTC (22:44 JST))
Date: 2026-12-09

## Context

The track geometry of all of Japan has to reach the browser as vector tiles, together
with the web app and the graph files. The owner's other web apps run on Cloudflare
Workers.

## Options considered

1. One PMTiles archive as a Workers static asset: one file, but static assets answer a
   `Range` request with the whole file and status 200, not 206
   ([limitations](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/)),
   so PMTiles cannot read it.
2. PMTiles in R2 behind Worker code: works with ranges, but adds a bucket, a binding
   and code to run and maintain.
3. A directory of `{z}/{x}/{y}.pbf` tiles as Workers static assets: no code on the
   serving path, but one file per tile counts against the asset file limit.
4. A single GeoJSON file: no tiling, but too large for all of Japan.

## Decision

Choose option 3. tippecanoe (mise `conda:tippecanoe`, conda-forge 2.79.0) writes a
directory of tiles with `--no-tile-compression`, up to zoom 12; MapLibre overzooms
beyond it. Paths include the build ID: `tiles/<build_id>/{z}/{x}/{y}.pbf`. The Worker
configuration (`apps/web/cloudflare.config.ts`) serves the web build together with
`dist/`, `_headers` sets `Content-Type: application/x-protobuf` for `/tiles/*`, and the
SPA `notFoundHandling` is not used, so a missing tile answers 404 instead of
`index.html`. Deployment uses `risu729/wrangler-deploy-action` v4.

## Consequences

- The free plan allows 20,000 asset files per Worker; CI checks the file count of a
  build against that budget, and the maximum zoom is the main lever if it grows.
- A new build ID per build lets old and new tiles coexist during a deployment and
  avoids stale caches.
- Deployment needs a Cloudflare API token, added by the owner through risu729/infra,
  in the repository's `production` Environment
  ([delivery](../delivery.md#deployment)).

## Verification

- CI counts the files of a fixture build and fails above the budget; the scheduled
  build does the same for the real build before deploying.
- After the first deployment, a request for an existing tile returns
  `application/x-protobuf` and one for a missing tile returns 404.
