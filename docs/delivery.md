# Delivery

Nothing is deployed from this repository yet. This page covers the GitHub side (CI,
CodeQL, the data build, merging) and the planned deployment.

## Workflows

- [`ci.yml`](../.github/workflows/ci.yml) runs `mise run check` with the locked tools
  on every PR, every main push and on manual dispatch. Its single job, `CI Check`, is
  meant to be the required status check. A newer push to a PR cancels its older run;
  every main push finishes its own run. CI uses the synthetic fixtures in
  `tests/fixtures/` only and never downloads OpenStreetMap data.
- [`codeql.yml`](../.github/workflows/codeql.yml) analyzes `javascript-typescript`,
  `python` and `actions` with the `security-extended` queries and `build-mode: none` on
  every PR, every main push and weekly. It is risu729/kogane's workflow with another
  schedule. It is an advanced setup, so CodeQL default setup stays off; the two cannot
  run together.
- [`build-data.yml`](../.github/workflows/build-data.yml) builds and validates the
  data from OpenStreetMap weekly and on manual dispatch ([data build](#data-build)).
- [`refresh-osm.yml`](../.github/workflows/refresh-osm.yml) only refreshes the cached
  Japan extract, weekly between two data builds and on manual dispatch
  ([data build](#data-build)).

Every workflow starts with `permissions: {}` and grants each job only what it needs;
actions are pinned to full commit SHAs and checked by pinact, ghalint and zizmor.

### CodeQL availability

Code scanning needs a public repository or GitHub Advanced Security. The repository
was made public on 2026-12-09, and code scanning runs on every PR and on `main`.

## Repository configuration

The repository was created on 2026-12-09 as risu729/senro and made public the same day.
The owner chose the English name railnet at 15:17 UTC (00:17 JST on 12-10), and the
repository was renamed in its settings; GitHub redirects the old name. Its settings
(merge methods, the `main` ruleset, Actions permissions, secret scanning) have not been
aligned with the owner's other repositories yet; risu729/nebus's
[delivery document](https://github.com/risu729/nebus/blob/main/docs/delivery.md)
describes the reference. Changing them needs the owner's approval.

## Deployment (not wired)

The planned deployment serves the web app and the generated data as Cloudflare Workers
static assets ([ADR 0003](adr/0003-static-tiles-on-workers-assets.md)), deployed with
`risu729/wrangler-deploy-action` v4. The Worker configuration
([`apps/web/wrangler.jsonc`](../apps/web/wrangler.jsonc)) and the asset assembly
(`mise run //apps/web:assets`, [web](web.md#hosting)) exist, but deployment is not
wired yet:

- a Cloudflare API token is needed; the owner adds it through risu729/infra;
- the token and the account ID have to be stored as repository secrets;
- no deploy workflow exists.

## Data build

[`build-data.yml`](../.github/workflows/build-data.yml) runs weekly (Mondays
19:23 UTC (Tuesdays 04:23 JST)) and on manual dispatch. It has not run yet; nothing it
builds is deployed. Its `Build and validate` job:

1. restores the Japan extract from the Actions cache and runs
   `railnet-pipeline update-extract` on it, which updates it with `pyosmium-up-to-date`
   and downloads `https://download.geofabrik.de/asia/japan-latest.osm.pbf` only when
   the file is missing, unreadable, or too old to update
   ([data](data.md#openstreetmap-extract)); the file is saved to the cache (key
   `osm-japan-<run id>-<run attempt>`) only when it changed.;
2. downloads the `networks` artifact (`work/networks.json`) of the last successful
   run of this workflow on `main` (`actions: read`) as the baseline of the network
   comparison. When there is none, or the artifact is missing or expired, the build
   runs without a baseline and the report says so;
3. runs `mise run //pipeline:build` and `mise run //pipeline:tiles` under
   `/usr/bin/time -v`, which logs their peak memory (`Maximum resident set size`)
   ([data](data.md#validation));
4. shows the report on the run page and in the log (always, so it can be read without
   downloading), uploads the `report` artifact (always), and the `networks` and `dist`
   artifacts when the build passes.

A manual dispatch with `accept_changes` checked passes `--accept-changes` to the
build: large network changes against the baseline are reported but do not fail the
run, and the run's snapshot becomes the next baseline. Use it after reviewing a failed
run's report when the changes are real (for example a new line or a fixed join).

GitHub evicts caches that are not used for 7 days, so a weekly build alone could find
the cache gone and download the whole file again.
[`refresh-osm.yml`](../.github/workflows/refresh-osm.yml) runs the same extract steps
on Thursdays at 19:23 UTC (Fridays 04:23 JST), so the cache is used every 3 to 4 days.
Both workflows share the concurrency group `build-data`.

When the job does not succeed (a failure, a timeout or a cancelled run),
`Report a failed build` (`issues: write`) opens an issue titled "Data build failed"
with the report, or comments on the open one; `@` in the report is written as `&#64;`
so that OSM names mention nobody. Deployment of `dist/` is not wired
([above](#deployment-not-wired)). GitHub disables scheduled workflows in a public
repository after 60 days without activity.

## Merging

An agent merges its own PR with a squash merge once an independent review is done, its
findings and review threads are resolved, and `CI Check` passes on the final head
commit (and CodeQL, once code scanning is available). Before merging, read the PR's
description and comments: an open question to the owner blocks the merge. Never change
repository settings or rulesets to get a merge through, and do not use an administrator
bypass.

Renovate PRs merge through the shared preset's automerge. An agent merges another bot's
PR only when the owner asks, and never pushes to, closes or reopens a PR it did not
open, except to close a PR that its own merged PR superseded, with a comment linking it.

Delete branches whose contents are no longer needed, such as an agent branch whose PR
was merged or closed. Never delete a bot's branch or the branch of an open PR.
