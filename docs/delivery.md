# CI・デプロイ・マージ

この文書には GitHub の側（CI・CodeQL・データのビルド・マージ）と、Cloudflare へのデプロイを書く。デプロイは繋いであるが、資格情報を待っていて、まだ動いていない（[デプロイ](#デプロイ)）。

## ワークフロー

- [`ci.yml`](../.github/workflows/ci.yml) は、すべての PR、main へのすべての push、手動の実行で、ロックした道具で `mise run check` を動かす。ジョブは `CI Check` の 1 つだけで、必須のステータスチェックにする想定。PR に新しい push があると古い実行を取り消す。main への push はどれも自分の実行を最後まで終える。CI は `tests/fixtures/` の合成のフィクスチャだけを使い、OpenStreetMap のデータは決して落とさない。
- [`codeql.yml`](../.github/workflows/codeql.yml) は、すべての PR、main へのすべての push、毎週の実行で、`javascript-typescript`・`python`・`actions` を `security-extended` のクエリと `build-mode: none` で解析する。risu729/kogane のワークフローの日程を変えたもの。advanced setup なので、CodeQL の default setup は切ったままにする。2 つは一緒に動かせない。
- [`build-data.yml`](../.github/workflows/build-data.yml) は、毎週と手動の実行で、OpenStreetMap からデータを作って検証する（[データのビルド](#データのビルド)）。
- [`refresh-osm.yml`](../.github/workflows/refresh-osm.yml) は、キャッシュした日本の抽出ファイルを更新するだけで、2 回のデータのビルドの間に毎週と、手動の実行で動く（[データのビルド](#データのビルド)）。
- [`deploy.yml`](../.github/workflows/deploy.yml) は、`main` の先端を、最新のデータのビルドとともに Worker `railnet` にデプロイする（[デプロイ](#デプロイ)）。
- [`mise-audit.yml`](../.github/workflows/mise-audit.yml) は、すべての PR、main へのすべての push、毎日の実行（03:41 UTC（12:41 JST））、手動の実行で、`mise.toml` の道具の版の既知の脆弱性を `mise audit --no-global --format sarif` で調べ、コードスキャン（カテゴリ `mise-audit`）にアラートとして上げる。道具は入れず、`mise.lock` の版を読む。見つかった脆弱性ではジョブは失敗せず、失敗するのは調べられなかったときだけ。`mise upgrade --vulnerable` で該当する道具を上げる。脆弱性の情報源が無い道具（`conda:tippecanoe`）は「not checked」と出て調べない。ワークフローは risu729/github-notification-cleanup・risu729/renovate-config・risu729/tsconfigs のものと同じ中身にする。`CI Check` には入れない。

どのワークフローも `permissions: {}` から始め、各ジョブに要るものだけを与える。action はコミットの SHA 全体で固定し、pinact・ghalint・zizmor で確かめる。

### CodeQL を使える条件

コードスキャンには、公開の repo か GitHub Advanced Security が要る。この repo は 2026-12-09 に公開したので、コードスキャンはすべての PR と `main` で動く。

## repo の設定

この repo は 2026-12-09 に risu729/senro として作り、同じ日に公開した。オーナーは 15:17 UTC（12-10 00:17 JST）に英語の名前 railnet を選び、repo の設定で名前を変えた。GitHub は古い名前から転送する。設定（マージの方法、`main` の ruleset、Actions の権限、secret scanning）は、まだオーナーのほかの repo に揃えていない。手本は risu729/nebus の [delivery の文書](https://github.com/risu729/nebus/blob/main/docs/delivery.md) にある。変えるにはオーナーの承認が要る。

## デプロイ

Web アプリと生成したデータは、Cloudflare Workers の静的アセットとして（[ADR 0003](adr/0003-static-tiles-on-workers-assets.md)）、1 つの Worker `railnet` が Custom Domain `railnet.takuk.me` で配信する。オーナーは 2026-12-09 15:42 UTC（12-10 00:42 JST）にこのホストを選んだ。Worker は同じ分に Cloudflare の API で、404 を返す仮のものとして作った。`workers.dev` とプレビューの URL は切ってあり、route も Custom Domain も無い。最初のデプロイがこれを置き換える。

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
5. `risu729/wrangler-deploy-action` v4.0.1 の `dry-run` のモードで Build Output を検証する。
6. secret `CLOUDFLARE_API_TOKEN` か変数 `CLOUDFLARE_ACCOUNT_ID` が空なら、値を出さずに失敗する。
7. 同じ action の `production` のモードで、`production-strategy: deploy` と `deploy-triggers: 'true'` でデプロイする。`cf deploy --prebuilt` が版を公開し、action はそれがトラフィックの 100% を受けていることを確かめ、Custom Domain `railnet.takuk.me` を付けるか、変わっていないことを確かめる。

アプリは先端をチェックアウトするが、データは最後のデータのビルドのもので、それより古いことがある。そのため、グラフの形式（[繋がり](connectivity.md)）を変えたら、マージの直後に `main` でデータのビルドが要る。それまで、デプロイしたアプリは地図の代わりに形式のエラーを出す。

### 資格情報

デプロイのトークンは risu729/infra で作る（[PR 235](https://github.com/risu729/infra/pull/235)、2026-12-09 16:41 UTC（12-10 01:41 JST）にマージ済み）。Worker `railnet` の Individual Workers Editor と、Custom Domain に要る `takuk.me` のゾーンの Workers Routes Write を持つ。オーナーはこれを Environment `production` の secret `CLOUDFLARE_API_TOKEN` として、変数 `CLOUDFLARE_ACCOUNT_ID` の隣に入れ、Environment を `main` のブランチに限る。どちらもまだ無いので、それまでデプロイのジョブは資格情報の確かめで失敗する。

最初の上げは、仮の Worker を API で作ったので、cf のスクリプトの API の守りで止まることがある。そのときは一度だけ `cf deploy --force` を動かして仮のものを置き換え、トークンの範囲を決めるスクリプトのタグを残す。ワークフローは `--force` を決して渡さない。

## データのビルド

[`build-data.yml`](../.github/workflows/build-data.yml) は毎週（月曜 19:23 UTC（火曜 04:23 JST））と手動の実行で動く。その `Build and validate` のジョブは次のことをする。

1. 日本の抽出ファイルを Actions のキャッシュから戻し、`railnet-pipeline update-extract` を動かす。これは `pyosmium-up-to-date` でファイルを更新し、ファイルが無いか、読めないか、更新するには古すぎるときだけ `https://download.geofabrik.de/asia/japan-latest.osm.pbf` を落とす（[データ](data.md#openstreetmap-の抽出ファイル)）。ファイルは、変わったときだけキャッシュ（キーは `osm-japan-<run id>-<run attempt>`）に保存する。
2. この repo の `main` で、定期か手動で始まったこのワークフローの最後に成功した実行の `networks` のアーティファクト（`work/networks.json`）を、網の比較の基準として落とす（`actions: read`）。それが無いか、アーティファクトが無いか期限切れのときは、基準なしでビルドし、報告にそう書く。
3. `mise run //pipeline:build` と `mise run //pipeline:tiles` を `/usr/bin/time -v` の下で動かし、最大のメモリ（`Maximum resident set size`）をログに出す（[データ](data.md#検証)）。
4. 報告を実行のページとログに出し（落とさずに読めるよう、常に）、`report` のアーティファクトを上げ（常に）、ビルドが通ったときは `networks` と `dist` のアーティファクトも上げる。

`accept_changes` に印を付けた手動の実行は、ビルドに `--accept-changes` を渡す。基準に対する網の大きな変化は報告するが実行を失敗させず、その実行のスナップショットが次の基準になる。失敗した実行の報告を読み、変化が本物だったとき（新しい線や直した繋ぎ目など）に使う。

GitHub は 7 日使われないキャッシュを消すので、毎週のビルドだけではキャッシュが消えていて、ファイル全体を落とし直すことがある。[`refresh-osm.yml`](../.github/workflows/refresh-osm.yml) は、木曜 19:23 UTC（金曜 04:23 JST）に抽出ファイルの同じ手順を動かすので、キャッシュは 3〜4 日ごとに使われる。2 つのワークフローは並行の制御のグループ `build-data` を共有する。

「Data build failed」という題の issue は `main` のビルドの状態だけを表す。`main` の実行でジョブが成功しなかったとき（失敗・時間切れ・取り消し）は、`Report a failed build`（`issues: write`）がこの issue を報告とともに開くか、開いているものにコメントする。OSM の名前が誰にもメンションしないよう、報告の `@` は `&#64;` と書く。`main` の実行が成功したときは、`Close the failure issue`（`issues: write`）が開いているこの issue を、その実行へのリンクを付けて閉じる。ほかのブランチの手動の実行は変更を試すためのもので、結果はその実行のページにだけ残し、issue を開いたり閉じたりしない（2026-12-11、[issue 54](https://github.com/risu729/railnet/issues/54) にはエージェントのブランチの失敗だけが 3 回報告され、その間 `main` のビルドは成功していた）。`main` の成功した実行は、その `dist` のアーティファクトの[デプロイ](#デプロイ)を始める。GitHub は、公開の repo で 60 日動きの無い定期のワークフローを止める。

## マージ

エージェントは、独立したレビューが済み、その指摘とレビューのスレッドが片付き、最後の head のコミットで `CI Check` が通ったら（コードスキャンを使えるようになったら CodeQL も）、自分の PR を squash merge でマージする。マージの前に PR の説明とコメントを読む。オーナーへの未解決の問いがあればマージしない。マージを通すために repo の設定や ruleset を変えず、管理者による迂回を使わない。

Renovate の PR は、共通のプリセットの自動マージでマージされる。エージェントが手でマージしてよいのは、[AGENTS.md の「Renovate の PR」](../AGENTS.md#renovate-の-pr) の条件を満たすメジャーの更新だけ。エージェントがほかのボットの PR をマージするのはオーナーに頼まれたときだけで、自分が開いていない PR に push したり、閉じたり、開き直したりしない。ただし、自分のマージした PR で要らなくなった PR は、それへのリンクを付けたコメントとともに閉じてよい。

中身がもう要らないブランチ（PR がマージされたか閉じられたエージェントのブランチなど）は消す。ボットのブランチと、開いている PR のブランチは決して消さない。
