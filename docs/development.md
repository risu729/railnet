# Development

## Layout

| Path | Contents |
| --- | --- |
| `pipeline/` | Python uv project (package `railnet_pipeline`): OSM extraction, graph build, tiles; pytest and ruff |
| `apps/web/` | Vite, React and TypeScript web app (bun), the network Web Worker and the Worker config `cloudflare.config.ts` ([web](web.md)) |
| `data/overrides.yaml` | Reviewed corrections to OSM, each with a `source:` URL ([data](data.md#overrides)) |
| `data/expected/` | Expected connectivity checked against real builds ([data](data.md#validation)) |
| `tests/fixtures/` | Small synthetic `.osm` (XML) files used by CI, their overrides and expectations, and the graph files built from them (`expected-graph/`) |
| `docs/` | This documentation and the ADRs |

## Toolchain

Use Linux or WSL with mise. The tool lock targets `linux-x64`, matching hosted CI.

`mise.toml` is the monorepo root: `pipeline` and `apps/web` are config roots with their
own `mise.toml` for their tasks (run one as `mise run //pipeline:<task>`), and
`mise.lock` at the root locks every tool. `.mise/locks/` locks the dependencies of the
PyPI tool yamllint. The root pins:

- bun and Node for the web app, Python and uv for the pipeline;
- tippecanoe from conda-forge (`conda:tippecanoe`), which neither the mise registry nor
  aqua has;
- hk, pkl and the shared lint tools listed under [checks](#checks), plus ruff.

Bun installs mise's npm tools (`[settings.npm]`), as in risu729/kogane. Install mise
from its [official distribution](https://mise.jdx.dev/getting-started.html), then run:

```sh
mise trust
mise install --locked
mise run hooks:install
mise run fix
mise run check
```

| Task | What it does |
| --- | --- |
| `mise run check` | `hk check --all --no-fail-fast`: every check on every file, no rewrites |
| `mise run fix` | `hk fix --all --no-fail-fast`: apply formatting and supported fixes |
| `mise run hooks:install` | Install the pre-commit hook (`hk install --mise`) |
| `mise run checks` | Every project's `ci` task (`//...:ci`); `hk check` runs it |
| `mise run //apps/web:dev` | Start the web app's dev server with the development sample ([web](web.md#tasks)) |
| `mise run //apps/web:test` | The web app's `bun test` unit tests |
| `mise run //apps/web:build` | Build the web app into `apps/web/dist/` |

The web app's dependencies are locked in `apps/web/bun.lock`; its tasks run
`bun install --frozen-lockfile` first.

## Pipeline

`pipeline/` is a uv project (Python 3.14, `uv.lock`) with the package
`railnet_pipeline` and the command `railnet-pipeline`. Its dependencies are pyosmium
(`osmium`) and PyYAML, with pytest for tests; ruff's settings are in
`pipeline/pyproject.toml`. The tasks below run from the repository root, so paths are
relative to it; arguments after `--` go to the command.

| Task | What it does |
| --- | --- |
| `mise run //pipeline:test` | pytest on the synthetic fixtures, including a tippecanoe run and the file budget |
| `mise run //pipeline:build -- <input.osm.pbf> [--previous <networks.json>] [--accept-changes]` | Extract, build the graph, write `dist/graph/<build_id>/`, `work/segments.geojsonseq`, `work/boundaries.geojsonseq`, `work/networks.json` and `work/report.md`; exit 1 when validation fails |
| `mise run //pipeline:tiles` | Tile the last build into `dist/tiles/<build_id>/`, check the budget, write `dist/latest.json`; fail when tippecanoe has to leave out features at zoom 12 |
| `mise run //pipeline:update-extract -- <extract.osm.pbf>` | Update the extract with `pyosmium-up-to-date`, downloading it only when needed; print `downloaded`, `updated` or `unchanged` ([data](data.md#openstreetmap-extract)) |
| `mise run //pipeline:fixture` | Regenerate `tests/fixtures/expected-graph/` from `tests/fixtures/mini.osm` |
| `mise run //pipeline:ci` | Everything CI runs for the pipeline |

`build` reads `data/overrides.yaml` and every `data/expected/*.yaml` unless
`--overrides`, `--no-overrides` or `--expected` say otherwise, and writes to `dist/`
and `work/` unless `--dist` and `--work` say otherwise (both are ignored by Git).
`railnet-pipeline budget` checks `dist/` alone: at most 20,000 files (the Workers free
plan) and 25 MiB per file. To try a real extract locally, download a regional file
from Geofabrik once (regional files cut joins at their borders, which shows up in the
report) and run `build` and `tiles` on it.

How a build works:

1. Pass 1 streams the input once with a `railway`, `disused:railway`, `route`,
   `public_transport` and `landuse` key filter and writes the included ways, the route
   relations and the named station objects (station nodes, and closed ways and
   multipolygon relations tagged as a station or `landuse=railway`), plus every object
   they reference (with tags), to a small temporary file through pyosmium's
   `BackReferenceWriter`. Every other `landuse` object is dropped there.
2. Pass 2 reads only that file with a node-location cache and builds segments, blocks
   and links ([connectivity](connectivity.md)). Station areas give their centroid as a
   station point for the expected-connectivity checks only
   ([validation](data.md#validation)).
3. The writers produce the graph files, an RFC 8142 GeoJSON text sequence of the tile
   features for tippecanoe (one per block, way name and train protection), the network
   snapshot `networks.json`, the build report and the expected-connectivity results
   ([validation](data.md#validation)).

## Checks

`hk.pkl` imports the shared preset
[risu729/hk-config](https://github.com/risu729/hk-config) at a release tag and picks:

| Step or group | Checks |
| --- | --- |
| `oxlint` | JavaScript and TypeScript lint |
| `oxfmt` | JavaScript, TypeScript and JSON formatting |
| `github-actions` | jactionlint (pedantic), pinact, ghalint (workflows and `action.yml`), zizmor (pedantic) |
| `tombi` | TOML lint and formatting |
| `rumdl` | Markdown lint and formatting |
| `yaml` | yamllint and yamlfmt |
| `typos` | Spelling |
| `hygiene` | Line endings, final newlines, whitespace, merge markers, symlinks, shebangs |
| `shellcheck` | Shell scripts |
| `mise` | mise configuration formatting and task validation |
| `hk-validate`, `pkl-format` | hk configuration |
| `betterleaks` | Secrets |
| `ruff`, `ruff-format` | Python lint and formatting (risu729/kogane's steps; the catalog has no Python group) |
| `projects` | Check hook only: `mise run --continue-on-error checks`, the projects' type checks, tests and builds |

`hk.pkl` excludes `**/fixtures/**` so that the synthetic OSM fixtures keep their exact
bytes. `.oxlintrc.json` turns oxlint's correctness and suspicious categories into
errors, as in risu729/kogane. The `projects` step runs the root `checks` task, which
depends on every project's `ci` task: `//pipeline:ci` (pytest) and `//apps/web:ci`
(type check, `bun test` and `vite build`).

Checks need no cloud credentials and never download OpenStreetMap data. pinact and
zizmor's online audits read upstream action tags with the `GITHUB_TOKEN` that CI passes
(the job's read-only token).

## Updating dependencies

Renovate inherits the [shared preset](https://github.com/risu729/renovate-config)
through [`.github/renovate.json`](../.github/renovate.json), with no repository
overrides. The preset pins versions and waits one day after a release where timestamps
are available, automerges what it allows once the required checks pass, and also
updates the mise version in workflows and the hk-config imports in `hk.pkl`.

After changing a pinned tool version by hand, run `mise install`, review `mise.lock` and
`.mise/locks/`, and run the full checks.

## Reference configuration

The tooling follows these repositories, read on 2026-12-09:

- risu729/nebus: task names, `hk.pkl`, the `CI Check` workflow, `AGENTS.md` and the
  documentation layout.
- risu729/kogane: the mise monorepo layout, bun, the ruff steps, the CodeQL
  workflow, the web app's `tsconfig.json`, `.oxlintrc.json` and task names, and the
  `checks` task run from hk's check hook.
