# CI・デプロイ・マージ

この文書には GitHub の側（CI・CodeQL・データのビルド・マージ）と、Cloudflare へのデプロイを書く。[railnet.takuk.me](https://railnet.takuk.me/) で公開中（[初回公開](#初回公開)）。

## ワークフロー

- [`ci.yml`](../.github/workflows/ci.yml) は、すべての PR、main へのすべての push、手動の実行で、ロックした道具で `mise run check` を動かす。ジョブは `CI Check` の 1 つだけで、`main` の ruleset の必須のステータスチェック（[repo の設定](#repo-の設定)）。PR に新しい push があると古い実行を取り消す。main への push はどれも自分の実行を最後まで終える。CI は `tests/fixtures/` の合成のフィクスチャだけを使い、OpenStreetMap のデータは決して落とさない。
- [`codeql.yml`](../.github/workflows/codeql.yml) は、すべての PR、main へのすべての push、毎週の実行で、`javascript-typescript`・`python`・`actions` を `security-extended` のクエリと `build-mode: none` で解析する。risu729/kogane のワークフローの日程を変えたもの。advanced setup なので、CodeQL の default setup は切ったままにする。2 つは一緒に動かせない。
- [`build-data.yml`](../.github/workflows/build-data.yml) は、毎週と手動の実行で、OpenStreetMap からデータを作って検証する（[データのビルド](#データのビルド)）。
- [`refresh-osm.yml`](../.github/workflows/refresh-osm.yml) は、キャッシュした日本の抽出ファイルを更新するだけで、2 回のデータのビルドの間に毎週と、手動の実行で動く（[データのビルド](#データのビルド)）。
- [`deploy.yml`](../.github/workflows/deploy.yml) は、`main` の先端を、最新のデータのビルドとともに Worker `railnet` にデプロイする（[デプロイ](#デプロイ)）。
- [`mise-audit.yml`](../.github/workflows/mise-audit.yml) の `Audit mise tools` は、mise の TOML ファイル・`mise.lock`・このワークフローを変更した PR、main へのすべての push、毎日（03:41 UTC（12:41 JST））、手動実行で動く。`mise audit --no-global --monorepo --format sarif` でルートと各プロジェクトの道具の版を調べ、結果をコードスキャン（カテゴリ `mise-audit`）に送る。道具を追加・更新したら警告とアラートを確認する。脆弱性の検出ではマージを止めず、監査が完了しなかったときはジョブが失敗する。情報源がない `conda:tippecanoe` は対象外。

どのワークフローも `permissions: {}` から始め、各ジョブに要るものだけを与える。action はリリースのタグ（`actions/checkout@v7.0.1`）で参照し、`.github/workflows/actions.lock` が各タグのコミットを記録する。arbitre と gh-actions-lock で確かめる。

### CodeQL を使える条件

コードスキャンには、公開の repo か GitHub Advanced Security が要る。この repo は 2026-12-09 に公開したので、コードスキャンはすべての PR と `main` で動く。

## repo の設定

この repo は 2026-12-09 に risu729/senro として作り、同じ日に公開した。オーナーは 15:17 UTC（12-10 00:17 JST）に英語の名前 railnet を選び、repo の設定で名前を変えた。GitHub は古い名前から転送する。設定（マージの方法、`main` の ruleset、Actions の権限、secret scanning）はオーナーのほかの repo と共通で、risu729/infra の Terraform（`github/`）が管理する。変えるときは infra に PR を出す。オーナーの承認が要る。

`main` の ruleset は 2026-12-24 に足した。変更は PR からの squash merge だけで、レビューのスレッドの解決、`CI Check`、CodeQL の結果が要る。直接の push、force push、削除はできない。同じ日に GitHub の自動マージも有効にした。それまでは ruleset が無く、自動マージが CI を待てないので切っていた。オーナーは 2026-12-24 の 03:16 UTC（12:16 JST）に自動マージを、03:57 UTC（12:57 JST）に ruleset を承認した。

[不具合](../.github/ISSUE_TEMPLATE/1-bug.yml)と[線路のデータの誤り](../.github/ISSUE_TEMPLATE/2-data.yml)のフォームでは `type: bug`、[要望](../.github/ISSUE_TEMPLATE/3-feature.yml)のフォームでは `type: feature` を issue に付ける。画面の不具合には `area: web`、線路のデータの誤りには `area: data` も付ける。フォームで決まらない分類は[エージェントの手順](../AGENTS.md#issue-のラベル)に従って補う。PR には分類用のラベルを付けない（2026-12-20 17:02 UTC（12-21 02:02 JST）に記録）。

## デプロイ

Web アプリと生成したデータは、Cloudflare Workers の静的アセットとして（[ADR 0003](adr/0003-static-tiles-on-workers-assets.md)）、1 つの Worker `railnet` が `railnet.takuk.me` で配信する。オーナーは 2026-12-09 15:42 UTC（12-10 00:42 JST）にこのホストを選んだ。ホスト名は [risu729/infra](https://github.com/risu729/infra) が管理するので、`cloudflare.config.ts` には書かない。`workers.dev` とプレビューの URL は無効にしている。

### デプロイが動くとき

[`deploy.yml`](../.github/workflows/deploy.yml) は次のときに動く。

- この repo の `main` で、定期か手動で始まった `Data build` の実行が成功したとき（新しいデータ）。
- この repo の `main` への push で始まった `CI` の実行が成功したとき（マージした変更）。
- `main` での手動の実行。

PR・ほかのブランチ・fork の実行は何もデプロイしない。最初のジョブ `Choose the commit` は `main` の今の先端を読み、そのコミットに `main` での成功した CI の実行があるときだけ先へ進む。動くきっかけになったコミットではなく、常に先端をデプロイするので、遅れた実行が新しいデプロイを巻き戻すことはない。CI がまだ通っていない先端は、その CI の実行が成功したときにデプロイする。すべての実行は並行の制御のグループ `deploy-production` を共有するので、デプロイは重ならない。待っている実行は、動いている実行を取り消さずに待つ。

### デプロイするもの

`Deploy to production` は GitHub の Environment `production` で動き、次のことをする。

1. 選んだコミットをチェックアウトする。
2. この repo の `main` で、定期か手動で始まった最後に成功した `Data build` の実行の `dist` のアーティファクトを `dist/` に落とす（`actions: read`）。実行の head のブランチだけでは見分けられない。`main` という名前のブランチからの fork の PR は、`build-data.yml` に自分のきっかけを足して、どんなアーティファクトでも上げられる。そういう実行が無いか、アーティファクトが無いか期限切れのときは、ジョブはメッセージを出して失敗し、何もデプロイしない。`main` でデータのビルドをもう一度動かす。
3. `mise run //apps/web:worker` を動かす。これはアセットを組み立て（`mise run //apps/web:assets`、[Web アプリ](web.md#配信)）、cf の dry run でそこから cf の Build Output（`apps/web/.cloudflare/output/v1`）を書く。
4. 組み立てたアセットを、無料プランの上限（20,000 ファイル、1 ファイル 25 MiB）と `railnet-pipeline budget` で照らす。
5. `risu729/wrangler-deploy-action` の `dry-run` のモードで Build Output を検証する。
6. secret `CLOUDFLARE_API_TOKEN` か変数 `CLOUDFLARE_ACCOUNT_ID` が空なら、値を出さずに失敗する。
7. 同じ action の `production` のモードで、`production-strategy: deploy` と `deploy-triggers: 'true'` でデプロイする。`cf deploy --prebuilt` が版を公開し、action はそれがトラフィックの 100% を受けていることを確かめる。`workers.dev` とプレビューの URL の設定もこのとき反映する。

アプリは先端をチェックアウトするが、データは最後のデータのビルドのもので、それより古いことがある。そのため、グラフの形式（[繋がり](connectivity.md)）を変えたら、マージの直後に `main` でデータのビルドが要る。それまで、デプロイしたアプリは地図の代わりに形式のエラーを出す。

### 資格情報

GitHub の Environment `production` からデプロイできるブランチは `main` だけ。Cloudflare のアカウント ID を変数 `CLOUDFLARE_ACCOUNT_ID`、デプロイ用トークンを secret `CLOUDFLARE_API_TOKEN` に登録している。トークンは [infra の PR 235](https://github.com/risu729/infra/pull/235) で定義し、[移行時の実行](https://github.com/risu729/infra/actions/runs/49508624165)で作成した。権限は Worker `railnet` の Individual Workers Editor と、`takuk.me` ゾーンの Workers Routes Write。

### 初回公開

2026-12-15 に、404 を返す仮の Worker をビルド済みのアプリとデータで手動で置き換えた。続いて [PR 9](https://github.com/risu729/railnet/pull/9) で追加した通常の [Deploy ワークフロー](https://github.com/risu729/railnet/actions/runs/49511418778)を手動で起動し、09:47 UTC（18:47 JST）に `main` の [4aff42a](https://github.com/risu729/railnet/commit/4aff42a86fda5908dfd6a51251d3437daa1553ae) のデプロイが成功した。ワークフローは `--force` を渡さない。

同日 09:50 UTC（18:50 JST）にトップページと [latest.json](https://railnet.takuk.me/latest.json) を確認した。データのビルド ID は `20261209T212055Z-47ce9255` で、`graph.meta.json` は HTTP 200、最大のタイル `5/28/12.pbf` は HTTP 200 で `application/x-protobuf`、存在しないタイル `12/0/0.pbf` は HTTP 404 を返した。

## データのビルド

[`build-data.yml`](../.github/workflows/build-data.yml) は毎週（月曜 19:23 UTC（火曜 04:23 JST））と手動の実行で動く。その `Build and validate` のジョブは次のことをする。

1. 日本の抽出ファイルを Actions のキャッシュから戻し、`railnet-pipeline update-extract` を動かす。これは `pyosmium-up-to-date` でファイルを更新し、ファイルが無いか、読めないか、更新するには古すぎるときだけ `https://download.geofabrik.de/asia/japan-latest.osm.pbf` を落とす（[データ](data.md#openstreetmap-の抽出ファイル)）。ファイルは、変わったときだけキャッシュ（キーは `osm-japan-<run id>-<run attempt>`）に保存する。
2. この repo の `main` で、定期か手動で始まったこのワークフローの最後に成功した実行の `networks` のアーティファクト（`build/railnet/networks.json`）を、網の比較の基準として落とす（`actions: read`）。それが無いか、アーティファクトが無いか期限切れのときは、基準なしでビルドし、報告にそう書く。
3. `mise run //pipeline:build` と `mise run //pipeline:tiles` を `/usr/bin/time -v` の下で動かし、最大のメモリ（`Maximum resident set size`）をログに出す（[データ](data.md#検証)）。
4. 報告を実行のページとログに出し（落とさずに読めるよう、常に）、`report` のアーティファクトを上げ（常に）、ビルドが通ったときは `networks` と `dist` のアーティファクトも上げる。

`accept_changes` に印を付けた手動の実行は、ビルドに `--accept-changes` を渡す。基準に対する網の大きな変化は報告するが実行を失敗させず、その実行のスナップショットが次の基準になる。失敗した実行の報告を読み、変化が本物だったとき（新しい線や直した繋ぎ目など）に使う。

GitHub は 7 日使われないキャッシュを消すので、毎週のビルドだけではキャッシュが消えていて、ファイル全体を落とし直すことがある。[`refresh-osm.yml`](../.github/workflows/refresh-osm.yml) は、木曜 19:23 UTC（金曜 04:23 JST）に抽出ファイルの同じ手順を動かすので、キャッシュは 3〜4 日ごとに使われる。2 つのワークフローは並行の制御のグループ `build-data` を共有する。

「Data build failed」という題の issue は `main` のビルドの状態だけを表す。`main` の実行でジョブが成功しなかったとき（失敗・時間切れ・取り消し）は、`Report a failed build`（`issues: write`）がこの issue を報告とともに開くか、開いているものにコメントする。OSM の名前が誰にもメンションしないよう、報告の `@` は `&#64;` と書く。`main` の実行が成功したときは、`Close the failure issue`（`issues: write`）が開いているこの issue を、その実行へのリンクを付けて閉じる。ほかのブランチの手動の実行は変更を試すためのもので、結果はその実行のページにだけ残し、issue を開いたり閉じたりしない（2026-12-11、[issue 54](https://github.com/risu729/railnet/issues/54) にはエージェントのブランチの失敗だけが 3 回報告され、その間 `main` のビルドは成功していた）。`main` の成功した実行は、その `dist` のアーティファクトの[デプロイ](#デプロイ)を始める。GitHub は、公開の repo で 60 日動きの無い定期のワークフローを止める。

## マージ

エージェントは、独立したレビューが済み、その指摘とレビューのスレッドが片付き、最後の head のコミットで `CI Check` と CodeQL が通ったら、自分の PR を squash merge でマージする。マージの前に PR の説明とコメントを読む。オーナーへの未解決の問いがあればマージしない。マージを通すために repo の設定や ruleset を変えず、管理者による迂回を使わない。

Renovate の PR は、共通のプリセットの自動マージでマージされる。エージェントが手でマージしてよいのは、[AGENTS.md の「Renovate の PR」](../AGENTS.md#renovate-の-pr) に従って確かめたメジャーの更新だけ。エージェントがほかのボットの PR をマージするのはオーナーに頼まれたときだけで、自分が開いていない PR に push したり、閉じたり、開き直したりしない。ただし、自分のマージした PR で要らなくなった PR は、Renovate の PR を除き、それへのリンクを付けたコメントとともに閉じてよい。

中身がもう要らないブランチ（PR がマージされたか閉じられたエージェントのブランチなど）は消す。ボットのブランチと、開いている PR のブランチは決して消さない。
