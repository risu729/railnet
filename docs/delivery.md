# Delivery

Nothing is deployed from this repository yet. This page covers the GitHub side (CI,
CodeQL, merging) and the planned deployment and data build.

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

Every workflow starts with `permissions: {}` and grants each job only what it needs;
actions are pinned to full commit SHAs and checked by pinact, ghalint and zizmor.

### CodeQL availability

Code scanning needs a public repository or GitHub Advanced Security. The repository is
private as of 2026-12-09, so the analysis cannot upload its results and the CodeQL jobs
are expected to fail until the repository is made public or Advanced Security is
enabled. Until the pipeline lands, the `python` job also has no source code to
analyze.

## Repository configuration

The repository was created on 2026-12-09 and is private. Its settings (merge methods,
the `main` ruleset, Actions permissions, secret scanning) have not been aligned with
the owner's other repositories yet; risu729/nebus's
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

## Data build (planned)

A scheduled workflow (weekly, plus `workflow_dispatch`) will download or update the
Japan extract, run the pipeline, validate the result ([data](data.md#validation)) and
deploy only when validation passes. On failure it publishes nothing and opens an issue.
The workflow does not exist yet. GitHub disables scheduled workflows in a public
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
