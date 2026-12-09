# Development

## Layout

| Path | Contents |
| --- | --- |
| `pipeline/` | Python uv project (package `senro_pipeline`): OSM extraction, graph build, tiles; pytest and ruff |
| `apps/web/` | Vite, React and TypeScript web app (bun), the network Web Worker and the Worker config `wrangler.jsonc` ([web](web.md)) |
| `data/overrides.yaml` | Reviewed corrections to OSM, each with a `source:` URL ([data](data.md#overrides)) |
| `data/expected/` | Expected connectivity checked against real builds ([data](data.md#validation)) |
| `tests/fixtures/` | Small synthetic `.osm` (XML) files used by CI |
| `docs/` | This documentation and the ADRs |

`pipeline/` does not exist beyond its `mise.toml` yet; it lands in its own PR.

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
| `mise run checks` | Every project's `ci` task (`//apps/...:ci`); hk's check hook runs it |
| `mise run //apps/web:dev` | Start the web app's dev server with the development sample ([web](web.md#tasks)) |
| `mise run //apps/web:test` | The web app's `bun test` unit tests |
| `mise run //apps/web:build` | Build the web app into `apps/web/dist/` |

The web app's dependencies are locked in `apps/web/bun.lock`; its tasks run
`bun install --frozen-lockfile` first.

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
depends on every project's `ci` task: today `//apps/web:ci` (type check, `bun test` and
`vite build`); the pipeline's pytest suite joins when that project lands.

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
