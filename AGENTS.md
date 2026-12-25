# エージェント向けの決まり

この repo で作業するエージェントが毎回守る決まり。決まりはこのファイルだけに書き、ほかにエージェント向けの指示ファイルは置かない。

## 言葉と書き方

- この repo の文書（README・`docs/`・このファイル・`.github/` のテンプレート）、コミットメッセージ、PR・issue・レビューのコメントは日本語で書く（オーナー 2026-12-09 20:39 UTC（12-10 05:39 JST）「Repoは日本語でいいです」。それまでは英語だった）。
- 日本語の文書は改行で折り返さず、1つの段落・項目を1行に書く。日本語の途中の改行は、ブラウザによっては空白として表示されるため。
- コードの識別子は英語。コードとその設定ファイルのコメントは、そのファイルの今のコメントと同じ言葉で書く（今はどれも英語）。
- 決まり・文書・issue では、作業したエージェントの製品名を書かず「エージェント」と書く。使う道具は変わるため。
- 言葉を新しく作らず、具体的なもの（OSM の way ID・ファイル・グラフ形式のフィールド・コードの抜粋）を示す。秘密の値と非公開の入力は示さない。
- PR・issue・コミット・ワークフローの実行・URL は Markdown のリンクで書き、裸の `#123`・SHA・URL にしない。SHA は短い形で書く。
- 時刻は UTC で書き、日本時間を括弧で添える。例：`09:20 UTC（18:20 JST）`。

## issue のラベル

- issue の作成時に種類と該当する領域を付ける。既存の issue で不足に気づいたら、本文や関連するコードを読んで判断し、オーナーに確認せず補ってよい。既存の割り当ては残し、この repo にあるラベルだけを使う。PR には付けない。
- 種類は `type: bug`、`type: feature`、`type: docs`、`type: refactor`、`type: task`、`type: security` から主なものを1つ選ぶ。セキュリティ上の問題には、必要に応じて具体的な種類と `type: security` を併用する。
- 線路データや接続の誤りには `area: data`、データ処理やタイル生成には `area: pipeline`、地図の表示・操作には `area: web`、ビルドや配信には `area: ci`、依存関係には `area: dependencies` を使う。

## 決めたことは repo に残す

- コード・データ・設定を変える前に [docs/README.md](docs/README.md) と、その部分を受け持つ文書を読む。[docs/connectivity.md](docs/connectivity.md) はパイプラインと Web アプリの間の約束なので、両側とこの文書を一緒に変える。
- オーナーが決めた設計はすべて repo に記録する。大きいものは `docs/adr/` の ADR（状態・日付・背景・比べた案・決めたこと・結果・確かめ方）、ほかは受け持つ `docs/` の文書に日時と一緒に書く。記録は実装と同じ PR か、文書だけの PR で入れる。チャット・スレッド・エージェントの記憶にしかない決定は、記録されていないものとして扱う。
- 前の決定やオーナーの指示も、それだけで正しいとはしない。コードと今の根拠に照らして判断し、もっと良い設計があればオーナーに提案する。
- オーナーと設計を話し合っている間は、承認されるまでその設計の ADR・コード・PR を書かない。
- ファイルツリーには今の設計だけを置く。古くなった設計とそのファイルは、その場に残さず消す。Git の履歴に残る。
- 今の動き・これからの作業・日付つきの根拠を区別して書く。手元のチェックが通ったこと・Git の push・ワークフローの実行・デプロイは、それぞれ別の結果として書く。

## データとライセンス

- OpenStreetMap の抽出ファイル（`*.osm.pbf`）・レプリケーションの状態や差分・生成物（`dist/` の tiles・`graph.bin`・`graph.meta.json`・`latest.json`）はコミットしない。コミットするのは `tests/fixtures/` の小さな合成フィクスチャだけ。
- `data/overrides.yaml` のどの項目にも、読む人が開ける根拠（事業者の発表・配線略図.net のページなど）の `source:` URL を付ける。付いていない項目はマージしない。
- コードは MIT（[LICENSE](LICENSE)）。生成したタイルとグラフは OpenStreetMap から作ったデータベースで ODbL で公開し、そこに混ぜる `data/overrides.yaml` も ODbL。地図の画面には必ず「© OpenStreetMap contributors」を出す。ライセンスが許さない出典の中身は写さない（[データ](docs/data.md)）。
- CI は日本全体の抽出ファイル（約 2 GB）を落とさない。PR のチェックは合成フィクスチャだけでパイプラインを動かし、OSM のデータを落とすのは定期のデータビルドだけで、そのときは Geofabrik の節度ある取得の案内に従う（[データ](docs/data.md)）。

## repo の外を変えるとき

- 変更の用意やレビューを頼まれても、適用してよいことにはならない。Cloudflare と GitHub（repo の設定・secret・ruleset）で、新しい出費・削除や置き換え・デプロイの設定・資格情報や権限を広げることは、オーナーの承認を得てから行う。
- 資格情報・API トークン・暗号化していない秘密はコミットせず、秘密の値を表示しない。パスワード・パスキー・多要素認証はオーナーが済ませる。

## 設定の既定値

- ツールがもともと使う値を設定に書かない。repo に別の値が要るときだけ書く。既定値は文書ではなく、使っている版のツールのソースで確かめる（[外部の道具](#外部の道具)）。
- extends したプリセットの別の値を既定値に戻すための設定は残し、何を上書きしているかをコメントに書く。
- 既定値は、repo が許すツールのどの版でも同じでなければならない（mise なら `min_version` からのどの版も）。許す古い版で既定値が違うときは、同じ変更で最小の版を上げるか、値を残す。

## チェックとレビュー

- mise のタスクと共通の hk のチェックを使う（[開発](docs/development.md)）。push の前に `mise run fix`、続けて `mise run check` を実行する。PR の本文に、実行したコマンドと結果、実行しなかったものを書く。
- CI の外では、`mise install` が pre-commit のフックも入れる（`mise.toml` の `[hooks] postinstall` が `hk install --mise` を動かす）。コミットはこのフックを通す。`git commit --no-verify` や `HK=0` で飛ばさない。
- 通すためにチェックやテストを飛ばしたり、止めたり、緩めたりしない。原因を直す。
- 1つの PR では1つのことをする。それぞれ単独でレビューでき、受け持つ文書の変更も含める。
- Renovate が開いたもの以外のすべての PR は、文書だけの PR も含め、マージの前に、その変更を書いていないレビュアー（エージェントが書いた PR なら別のサブエージェント）のレビューを受ける。直すべき指摘を片付け、レビューの要約を PR の説明に書く。大きく変えたら再びレビューを受ける。

## マージ

[マージ](docs/delivery.md#マージ) に従う。マージの方法は squash だけ。ほかの repo の PR は、handbook の [repository ownership](https://github.com/risu729/handbook/blob/main/agents/repository-ownership.md) が認めるものだけを、その repo のレビュー・CI・リリースの決まりに従ってマージする（オーナー 2026-12-20）。

## 外部の道具

この repo は mise・hk・Renovate・bun・uv に大きく頼り、Cloudflare Workers の設定（`apps/web/cloudflare.config.ts`）も持つ。動きが大事で分からないときは、推測や文書だけに頼らず、使っている版（`mise.toml`・`mise.lock`・`apps/web/package.json`・`apps/web/bun.lock`・`pipeline/uv.lock`）のソースを読む。頼ったファイルと行を、その版のタグかコミットのパーマリンク（タグが無ければ npm のパッケージの版）で、それに頼る PR か文書に書く。

npm のバックエンドで道具を入れる mise の設定（`npm:<package>` か、`mise.lock` が `backend = "npm:..."` に解決する registry の短い名前）には、必ず `node` も書く。mise はこうしたパッケージを node なしでも（既定では組み込みの aube で）入れ、node を使うのは設定に node があるときだけ（[`get_dependencies`][mise-npm-deps]）。それでも入ったコマンドは、PATH の最初の `node` でパッケージのスクリプトを動かす。組み込みの aube は `exec node <script>` を動かす shim を書き（[`generate_posix_shim`][aube-posix-shim]）、bun は `#!/usr/bin/env node` の shebang のままスクリプトをリンクする。設定に node が無いと、道具はランナーや手元の node で動き、それはパッケージの `engines.node` より古いことがある。

## 関連する repo

共通の設定の repo はそれぞれ別にリリースし、使う repo はリリースした版を固定し、Renovate がその固定を上げる。

- [renovate-config](https://github.com/risu729/renovate-config) は Renovate のプリセットを提供する。使う repo は `.github/renovate.json` か `.github/renovate.json5` で継承する（この repo は `extends: ["github>risu729/renovate-config#<版>"]`）。
- [repo-checks](https://github.com/risu729/repo-checks) は hk の `presets.pkl` と `helpers.pkl` を提供する。使う repo は `hk.pkl` でリリースの Pkl パッケージから amends・import する（`package://github.com/risu729/repo-checks/releases/download/v<版>/repo-checks@<版>#/presets.pkl`）。
- [tsconfigs](https://github.com/risu729/tsconfigs) は npm のパッケージ `@risu729/tsconfigs` を提供する。使う repo は `package.json` で版を固定し、`tsconfig.json` で継承する。
- [wrangler-deploy-action](https://github.com/risu729/wrangler-deploy-action) は、ビルド済みの Cloudflare Workers を `cf` でデプロイする GitHub Action を提供する。共通の設定と同じく別にリリースし、呼ぶ repo はリリースのタグで参照して `.github/workflows/actions.lock` にそのコミットを記録し、Renovate がタグと lockfile を上げる。

[dotfiles](https://github.com/risu729/dotfiles)・[github-notification-cleanup](https://github.com/risu729/github-notification-cleanup)・[fuyugomori](https://github.com/risu729/fuyugomori) は 3 つの共通の設定をすべて使い、wrangler-deploy-action を呼ぶ。この repo も 3 つの共通の設定を使い、デプロイで wrangler-deploy-action を呼ぶ（[デプロイ](docs/delivery.md#デプロイ)）。wrangler-deploy-action は renovate-config と repo-checks を使う。共通の設定の repo も互いを使う。renovate-config は repo-checks と tsconfigs を、tsconfigs は renovate-config と repo-checks を、repo-checks は renovate-config を使う。

共通の設定の repo と wrangler-deploy-action には、ほかにも使う repo がある。それらを変える前に、その repo の AGENTS.md に従う。

## Renovate の PR

更新を誰が扱うかと毎日の確認は、handbook の [repository ownership](https://github.com/risu729/handbook/blob/main/agents/repository-ownership.md) と [daily development review](https://github.com/risu729/handbook/blob/main/agents/scheduled-tasks.md) に従う。この repo は handbook の担当表にある Repos プロジェクトが保守するので、ここの更新はすべて Repos が扱う。

Renovate の設定が許すものは Renovate が自動でマージするので、手でマージしない。メジャーの更新か、それを含むグループの PR は次のように扱う（オーナー 2026-12-20）。

- リリースノートと変更履歴を読み、分からないときは新しい版のソースを読む。この repo への影響を確かめる。
- コードや設定を変える必要があるとき、または取り入れたい機能があるときは、別の PR で変える。更新と同時に入れる必要があるときは、その PR に更新も含める。
- 変えるものが残っていなければ、[マージ](docs/delivery.md#マージ) の決まりに従ってマージする。

Renovate のブランチには push せず、PR を閉じたり開き直したりもしない。rebase が要るときは Renovate に頼む。

[共通のプリセット][preset]（使う repo はそのリリースを固定するので、`main` と違うときは固定したタグを見る）は、タイムスタンプのあるリリースから 1 日待つ（`minimumReleaseAge`）。`risu729/**` と `@risu729/**` のパッケージは待たない。マイナー・パッチ・pin・digest・ロックファイルの保守の更新と、CalVer を使う mise 自身のすべての更新（メジャーも）を自動でマージする。Renovate はそれらに GitHub の自動マージを設定し、必須のチェックが通ると GitHub がマージする（Renovate の既定の `platformAutomerge: true`）。開いたままの Renovate の PR は、たいていチェックが失敗しているか、メジャーの更新である。

Renovate の PR が失敗したら、再実行せずに根本の原因を探す。同じ更新はよく複数の repo に同時に来る（hk・oxlint・mise など共通の開発の道具）。ほかの repo の同じ更新も確かめ、原因を 1 回直し、影響を受ける repo のうち、handbook の担当の決まりで Repos が受け持つものすべてに同じ直しを入れる。原因が共通の設定の repo にあるときは、リリースが出るよう `fix:` か `feat:` のコミットでそこを直す。使う repo は、固定を上げる Renovate の更新でそれを受け取る。

[preset]: https://github.com/risu729/renovate-config/blob/main/src/default.json5
[mise-npm-deps]: https://github.com/jdx/mise/blob/v2026.11.8/src/backend/npm.rs#L1039-L1046
[aube-posix-shim]: https://github.com/aubepkg/aube/blob/v2.10.0/crates/aube-linker/src/sys.rs#L1093-L1124
