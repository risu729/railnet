# 開発

## 構成

| パス | 中身 |
| --- | --- |
| `pipeline/` | Python の uv プロジェクト（パッケージ `railnet_pipeline`）：OSM からの抽出、グラフのビルド、タイル。pytest と ruff |
| `apps/web/` | Vite・React・TypeScript の Web アプリ（bun）、網の計算の Web Worker、Worker の設定 `cloudflare.config.ts`（[Web アプリ](web.md)） |
| `data/overrides.yaml` | OSM への確かめた補正。どれにも `source:` の URL がある（[データ](data.md#補正)） |
| `data/expected/` | 本物のビルドで確かめる繋がりの期待値（[データ](data.md#検証)） |
| `tests/fixtures/` | CI が使う小さな合成の `.osm`（XML）ファイルと、その補正と期待値、そこから作ったグラフのファイル（`expected-graph/`） |
| `docs/` | この文書群と ADR |

## 道具

Linux か WSL、macOS（arm64）で mise を使う。道具のロックは、mise のデフォルトの対象から Intel macOS と Windows を除いたもの（`linux-x64`、`linux-x64-musl`、`linux-arm64`、`linux-arm64-musl`、`macos-arm64`）にしている（2026-12-18 のオーナーの決定。ほかの risu729 のリポと揃える）。

`mise.toml` はモノレポのルートで、`pipeline` と `apps/web` は、それぞれのタスクを持つ `mise.toml` のある設定のルートである（`mise run //pipeline:<task>` のように動かす）。ルートの `mise.lock` がすべての道具をロックする。ルートのタスクは `mise.toml` の `[tasks]` に書き、`tasks.toml` のような別のファイルと `[task_config] includes` は使わない。ファイルのタスクが要るときは、mise が既定で読む `mise-tasks/` に置く（オーナーが 2026-12-18 18:04 UTC（12-19 03:04 JST）に決めた）。ルートで固定するのは次のもの。

- Web アプリの bun と Node、パイプラインの Python と uv。
- conda-forge の tippecanoe（`conda:tippecanoe`）。mise の registry にも aqua にも無い。
- hk と pkl、[チェック](#チェック) に挙げた共通の lint の道具、ruff。

Oxfmt は Aqua backend で公式の単体バイナリを入れ、ダウンロード URL とチェックサムを `mise.lock` に固定する。mise を [公式の配布](https://mise.jdx.dev/getting-started.html) から入れ、次を動かす。

```sh
mise trust
mise install --locked
mise run fix
mise run check
```

CI の外では、`mise install` が `mise.toml` の `[hooks] postinstall` で `hk install --mise` も動かし、pre-commit のフックを入れる。

| タスク | すること |
| --- | --- |
| `mise run check` | `hk check --all --no-fail-fast`：すべてのファイルですべてのチェックを動かし、書き換えない。GitHub Actions の上では `--github-annotations` も付け、指摘と失敗した手順を annotation とジョブの summary に出す |
| `mise run fix` | `hk fix --all --no-fail-fast`：整形と、直せる指摘の修正をかける |
| `mise run checks` | 各プロジェクトの `ci` タスク（`//...:ci`）。`hk check` が動かす |
| `mise run //apps/web:dev` | 開発用のサンプルで Web アプリの開発サーバーを起動する（[Web アプリ](web.md#タスク)） |
| `mise run //apps/web:test` | Web アプリの `bun test` の単体テスト |
| `mise run //apps/web:build` | Web アプリを `apps/web/dist/` にビルドする |

Web アプリの依存関係は `apps/web/bun.lock` でロックする。入れるのは `apps/web/mise.toml` の mise の deps のプロバイダー `[deps.bun]` だけで、`auto = true` により、`apps/web` のタスク（`mise run //apps/web:<task>`、`checks` から動くものも）と `mise exec` の前に `bun install --frozen-lockfile` を動かし、`bun.lock` と `package.json` が変わらず `node_modules` があるあいだは飛ばす。インストールのタスクや、タスクの中のインストールのコマンド、CI の `bun install` の手順は足さない。hk の `tsrs` の前だけは、隠した手順 `web-deps`（下の表）が `mise --cd apps/web deps install` で同じプロバイダーを動かす。設定するのは既定と違う `auto` と `run`（既定は `auto = false`、`bun install`）だけ。`[deps]` は mise では実験的な機能で、ルートの `experimental = true` が要る。`apps/web/bunfig.toml` の `minimumReleaseAge = "1d"` により、bun が版を選ぶとき（`bun add`・`bun update`・ロックの作り直し）は公開から 1 日以上たった版だけを使う。共通の Renovate のプリセットが 1 日待つのと揃えている。プリセットは `@risu729/**` をリリースの直後に上げるので、`minimumReleaseAgeExcludes` で `@risu729/tsconfigs` だけを外す。

Web アプリの `tsconfig.json` は、共通の [risu729/tsconfigs](https://github.com/risu729/tsconfigs) の `@risu729/tsconfigs/bundler`（`package.json` で版を固定し、Renovate が上げる）を継承し、この repo に要るもの（`target`・DOM を含む `lib`・`types`・`jsx`・`include`）だけを書く。プリセットの `incremental` が `tsrs` に書かせる `*.tsbuildinfo` は Git で無視する。

## パイプライン

`pipeline/` は uv のプロジェクト（Python 3.15、`uv.lock`）で、パッケージ `railnet_pipeline` とコマンド `railnet-pipeline` を持つ。依存関係は pyosmium（`osmium`）と PyYAML で、テストには pytest を使う。Ruff は repo-checks の共通ルールを使う。`hk.pkl` で Python の対象バージョンと自作モジュールの検索先を指定し、路線名に含まれる全角の括弧を許可している。下のタスクは repo のルートで動くので、パスはルートからの相対パス。`--` の後の引数はコマンドに渡る。

| タスク | すること |
| --- | --- |
| `mise run //pipeline:test` | 合成のフィクスチャで pytest。tippecanoe の実行とファイルの上限（budget）の確認を含む |
| `mise run //pipeline:build -- <input.osm.pbf> [--previous <networks.json>] [--accept-changes]` | 抽出し、グラフを作り、`dist/graph/<build_id>/`・`build/railnet/segments.geojsonseq`・`build/railnet/boundaries.geojsonseq`・`build/railnet/networks.json`・`build/railnet/report.md` を書く。検証が失敗すると 1 で終わる |
| `mise run //pipeline:tiles` | 最後のビルドを `dist/tiles/<build_id>/` にタイル化し、上限を確かめ、`dist/latest.json` を書く。tippecanoe がズーム 12 で地物を落とさなければならないときは失敗する |
| `mise run //pipeline:update-extract -- <extract.osm.pbf>` | `pyosmium-up-to-date` で抽出ファイルを更新し、要るときだけ落とす。`downloaded`・`updated`・`unchanged` を出す（[データ](data.md#openstreetmap-の抽出ファイル)） |
| `mise run //pipeline:fixture` | `tests/fixtures/mini.osm` から `tests/fixtures/expected-graph/` を作り直す |
| `mise run //pipeline:ci` | CI がパイプラインで動かすものすべて |

`build` は、`--overrides`・`--no-overrides`・`--expected` で指定しない限り `data/overrides.yaml` とすべての `data/expected/*.yaml` を読み、`--dist` と `--work` で指定しない限り `dist/` と `build/railnet/` に書く（どちらも Git で無視する）。`railnet-pipeline budget` は `dist/` だけを確かめる。ファイルは 20,000 個まで（Workers の無料プラン）、1 ファイル 25 MiB まで。本物の抽出ファイルを手元で試すには、Geofabrik から地域のファイルを一度落とし（地域のファイルは境で繋ぎ目を切り、それが報告に出る）、それで `build` と `tiles` を動かす。

ビルドの流れ：

1. 1 回目の走査は、`railway`・`disused:railway`・`route`・`route_master`・`public_transport`・`landuse` のキーで絞り込みながら入力を 1 回流し、含める way、路線の relation とそれをまとめる名前のある `route_master` の relation、名前のある駅のオブジェクト（駅の node と、駅か `landuse=railway` としてタグ付けされた閉じた way とマルチポリゴンの relation）と、それらが参照するすべてのオブジェクト（タグ付き）を、pyosmium の `BackReferenceWriter` で小さな一時ファイルに書く。ほかの `landuse` のオブジェクトはそこで捨てる。
2. 2 回目の走査は、node の位置のキャッシュを使ってそのファイルだけを読み、セグメント・ブロック・リンクを作る（[繋がり](connectivity.md)）。駅の範囲は、繋がりの期待値のチェックのためだけに、重心を駅の点として与える（[検証](data.md#検証)）。
3. 書き出しの部分が、グラフのファイル、tippecanoe に渡すタイルの地物の RFC 8142 の GeoJSON テキストシーケンス（ブロック・way の名前・保安装置の組ごとに 1 つ）、網のスナップショット `networks.json`、ビルドの報告、繋がりの期待値の結果を作る（[検証](data.md#検証)）。

## チェック

`hk.pkl` は共通のプリセット [risu729/repo-checks](https://github.com/risu729/repo-checks) をリリースのタグで読み込み、次を選ぶ。

| 手順かグループ | チェック |
| --- | --- |
| `oxlint` | JavaScript と TypeScript の lint |
| `oxfmt` | JavaScript・TypeScript・JSON の整形 |
| `tsrs` | `apps/web` の TypeScript の型チェック（`tsrs --noEmit`）。[tsrs](https://github.com/oxc-project/tsrs) は TypeScript 7 のコンパイラーを Rust に移植したもの。`apps/web/package.json` で固定した tsrs（`apps/web/node_modules/.bin/tsrs`）を使い、mise には `npm:tsrs` を足さない。その前に隠した手順 `web-deps` が `mise --cd apps/web deps install` で `apps/web/node_modules` を入れる。hk は tsrs を直接動かすので、`apps/web` のタスクの前に入れる mise の `[deps.bun]` が働かない。hk は別の実行グループの手順への `depends` を無視するので、`tsrs` は選ぶ一覧の最後に置き、`web-deps` と同じグループにする |
| `github-actions` | arbitre（pedantic。CI の `ci` プロファイルではオンラインの照会も。ワークフローと `action.yml`）、gh-actions-lock（`.github/workflows/actions.lock`） |
| `cf-config` | `cloudflare.config.ts` にホスト名（Custom Domain の `domains` と `triggers.fetch`）と cf が非推奨とする設定が無いこと（ast-grep） |
| `tombi` | TOML の lint と整形。表と dotted key の順序の乱れと空のキーは tombi の既定で警告になり、lint は警告でも失敗する。tombi はスキーマのカタログを 1 日キャッシュし、キャッシュが無いか古いときはネットワークが要る |
| `rumdl` | Markdown の lint と整形 |
| `ryl` | ryl（YAML の lint と整形） |
| `hygiene` | 改行コード、最後の改行、空白、マージの印、シンボリックリンク、shebang |
| `shellcheck` | シェルスクリプト |
| `mise` | mise の設定の整形とタスクの確認 |
| `hk-validate`、`pkl` | hk の設定（`hk-validate`、`pkl` で評価、`pkl-format`） |
| `betterleaks` | 秘密の値 |
| `ruff` | Python の lint と整形（`ruff` と `ruff-format`） |
| `projects` | check のフックだけ：`mise run --continue-on-error checks`。各プロジェクトのテスト・ビルド |

`hk.pkl` は、合成の OSM のフィクスチャがバイト列をそのまま保つよう `**/fixtures/**` を除外する。`.oxlintrc.json` は、risu729/kogane と同じく、oxlint の correctness と suspicious のカテゴリをエラーにする。`plugins` を書くと oxlint の既定のプラグイン（`unicorn`・`typescript`・`oxc`）が置き換わるので、`react` に加えてその 3 つを並べる（オーナーが 2026-12-11 に認めた。[PR 68](https://github.com/risu729/railnet/pull/68)）。`apps/web/src/networks/worker.ts` でだけ 2 つの規則を切る。`unicorn/require-post-message-target-origin` は、Web Worker の `postMessage` の 2 つ目の引数が転送するものの一覧か options で、`targetOrigin` ではないため。`unicorn/prefer-add-event-listener` は、Worker が `onmessage` のままでよいため。専用の Worker が受け取るのは起動したページからのメッセージだけで、確かめる origin が無いが、CodeQL の `js/missing-origin-check` は `addEventListener("message")` のハンドラーにはアラートを出す（[PR 74](https://github.com/risu729/railnet/pull/74)）。`projects` の手順はルートの `checks` タスクを動かし、それは各プロジェクトの `ci` タスクに依存する。`//pipeline:ci`（pytest）と `//apps/web:ci`（`bun test`、`vite build`）。

チェックにはクラウドの資格情報が要らず、OpenStreetMap のデータも決して落とさない。arbitre のオンラインの照会は、hk の `ci` プロファイル（GitHub Actions の中で `mise run check` が hk に渡す `--profile ci`）でだけ動き、CI が渡す `GITHUB_TOKEN`（ジョブの読み取り専用のトークン）で上流の action を読む。照会に失敗したものだけを飛ばして警告を出す。コミット時とローカルの `mise run check` では照会しない（repo-checks の [ADR 0004](https://github.com/risu729/repo-checks/blob/v9.0.0/docs/adr/0004-lint-github-actions-with-arbitre.md)）。

## 依存関係の更新

Renovate は [`.github/renovate.json`](../.github/renovate.json) を通して [共通のプリセット](https://github.com/risu729/renovate-config) を継承し、repo での上書きは無い。プリセットは版を固定し、タイムスタンプがあるときはリリースから 1 日待ち、許すものは必須のチェックが通ったら自動でマージし、ワークフローの中の mise の版と `hk.pkl` の repo-checks の読み込みも更新する。

固定した道具の版を手で変えたら、`mise install` を動かし、`mise.lock` と `.mise/locks/` を見直し、チェックをすべて動かす。

## 参考にした設定

道具の設定は、2026-12-09 に読んだ次の repo に倣っている。

- risu729/nebus：タスクの名前、`hk.pkl`、`CI Check` のワークフロー、`AGENTS.md`、文書の構成。
- risu729/kogane：mise のモノレポの構成、bun、CodeQL のワークフロー、Web アプリの `tsconfig.json`・`.oxlintrc.json`・タスクの名前、hk の check のフックから動かす `checks` タスク。
