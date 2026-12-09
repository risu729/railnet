# Agent instructions

Standing rules for any agent working in this repository. Rules live here only; the
repository has no other agent instruction file.

## Language and references

- Write everything in this repository in English: code comments, configuration
  comments, documentation, commit messages, PR and issue text, and review comments.
  Japanese stays only where it is data whose exact wording matters, such as an OSM
  `name` tag, a line name shown in the web UI or a fixture value. Agents talk with the
  owner in Japanese outside the repository (chat and threads).
- Rules, docs and issues say "an agent" and never name the agent product that does a
  piece of work, because the tools in use change.
- Show the concrete thing (an OSM way ID, a file, a field of the graph format or a code
  excerpt) instead of coining a term for it. Secret values and private inputs are never
  shown.
- Write every PR, issue, commit, workflow run and URL as a Markdown link, never a bare
  `#123`, SHA or URL. Use short SHAs.
- Give times in UTC with Japan time in parentheses, for example
  `09:20 UTC (18:20 JST)`.

## Decisions live in the repository

- Read [docs/README.md](docs/README.md) and the owning document before changing code,
  data or configuration. [docs/connectivity.md](docs/connectivity.md) is the contract
  between the pipeline and the web app; change both sides and the document together.
- Record every design decision the owner makes in the repository: larger ones in an
  ADR under `docs/adr/` (status, date, context, options considered, decision,
  consequences, verification), others in the owning `docs/` page with the date and
  time. Land the record with the implementation or as its own docs PR. A decision that
  exists only in a chat, thread or agent memory is not recorded.
- Earlier decisions and owner instructions are not authoritative by themselves. Judge
  them on merit against the code and current evidence, and propose a better design to
  the owner when one exists.
- While a design is under discussion with the owner, write no ADR, code or PR for it
  until the owner approves.
- Keep only the current design in the file tree. Remove superseded designs and their
  files instead of archiving them in place; Git history keeps them.
- Keep current behavior, proposed work and dated evidence distinct. Passing local
  checks, a Git push, a workflow run and a deployment are distinct outcomes.

## Data and licensing

- Never commit OpenStreetMap extracts (`*.osm.pbf`), replication state or diffs, or
  generated output (`dist/`: tiles, `graph.bin`, `graph.meta.json`, `latest.json`).
  Only the small synthetic fixtures under `tests/fixtures/` are committed.
- Every entry in `data/overrides.yaml` carries a `source:` URL to evidence a reader can
  open (an operator press release, a 配線略図.net page and the like). An entry without
  one is not merged.
- The code is MIT ([LICENSE](LICENSE)). The generated tiles and graph are a database
  derived from OpenStreetMap and are published under the ODbL, as is
  `data/overrides.yaml`, which is merged into them. Every map view shows
  "© OpenStreetMap contributors". Do not copy content from sources whose licence
  does not allow it ([data](docs/data.md)).
- CI never downloads the Japan extract (about 2 GB). PR checks run the pipeline on the
  synthetic fixtures only; only the scheduled data build downloads OSM data, and it
  follows Geofabrik's guidance on responsible downloads ([data](docs/data.md)).

## Remote changes

- A request to prepare or review a change does not authorize applying it. Obtain the
  owner's approval before new spending, deletion or replacement, any deployment
  setup, and any credential or permission expansion, in Cloudflare or GitHub
  (repository settings, secrets, rulesets).
- Never commit credentials, API tokens or unencrypted secrets, and do not print secret
  values. The owner completes passwords, passkeys and MFA.

## Configuration defaults

- Do not set a configuration option to the value its tool already uses. Leave it unset
  unless the repository needs a different value. Check the default in the tool's source
  at the version in use, not in its documentation.
- Keep a value equal to the default when it overrides a different value from an
  extended preset, and say in a comment what it overrides.

## Checks and review

- Use mise tasks and the shared hk checks ([development](docs/development.md)). Run
  `mise run fix`, then `mise run check` before pushing. State in the PR body which
  commands ran and their result, and say what was not run.
- Never skip, disable or loosen a check or test to get a passing result. Fix the cause.
- One PR per scope: each PR does one independently reviewable thing, with its owning
  docs.
- Every PR an agent writes that changes code, configuration, scripts or workflows gets
  an independent subagent review before merge; the reviewer did not author the change.
  Resolve actionable findings, and review again after material changes.

## Merging

Follow [merging](docs/delivery.md#merging). Squash is the only merge method.
