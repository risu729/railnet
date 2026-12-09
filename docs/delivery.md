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

Every workflow starts with `permissions: {}` and grants each job only what it needs;
actions are pinned to full commit SHAs and checked by pinact, ghalint and zizmor.

### CodeQL availability

Code scanning needs a public repository or GitHub Advanced Security. The repository is
private as of 2026-12-09, so the analysis cannot upload its results and the CodeQL jobs
are expected to fail until the repository is made public or Advanced Security is
enabled. Until the web app lands, the `javascript-typescript` job also has no source
code to analyze.

## Repository configuration

The repository was created on 2026-12-09 and is private. Its settings (merge methods,
the `main` ruleset, Actions permissions, secret scanning) have not been aligned with
the owner's other repositories yet; risu729/nebus's
[delivery document](https://github.com/risu729/nebus/blob/main/docs/delivery.md)
describes the reference. Changing them needs the owner's approval.

## Deployment (not wired)

The planned deployment serves the web app and the generated data as Cloudflare Workers
static assets ([ADR 0003](adr/0003-static-tiles-on-workers-assets.md)), deployed with
`risu729/wrangler-deploy-action` v4. It is not wired yet:

- a Cloudflare API token is needed; the owner adds it through risu729/infra;
- the token and the account ID have to be stored as repository secrets;
- no deploy workflow exists.

## Data build

[`build-data.yml`](../.github/workflows/build-data.yml) runs weekly (Mondays
19:23 UTC (Tuesdays 04:23 JST)) and on manual dispatch. It has not run yet; nothing it
builds is deployed. Its `Build and validate` job:

1. restores the Japan extract from the Actions cache and updates it with
   `pyosmium-up-to-date`, or downloads
   `https://download.geofabrik.de/asia/japan-latest.osm.pbf` when no cached copy exists
   or the update fails, then saves the file to the cache. GitHub evicts caches unused
   for 7 days, so a weekly run may find the cache gone and download the file again;
2. downloads the `graph` artifact of the last successful run (`actions: read`) for the
   network-length comparison;
3. runs `mise run //pipeline:build` and `mise run //pipeline:tiles`
   ([data](data.md#validation));
4. uploads the `report` artifact (always), and the `graph` and `dist` artifacts when the
   build passes.

When the job fails, `Report a failed build` (`issues: write`) opens an issue titled
"Data build failed" with the report, or comments on the open one. Deployment of `dist/`
is not wired ([above](#deployment-not-wired)). GitHub disables scheduled workflows in a
public repository after 60 days without activity.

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
