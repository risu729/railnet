# ADR 0003：静的なベクトルタイルを Cloudflare Workers の静的アセットで配信する

状態：承認済み（オーナーが 2026-12-09 13:44 UTC（22:44 JST）に承認）

日付：2026-12-09

## 背景

日本全体の線路の形を、Web アプリとグラフのファイルと一緒に、ベクトルタイルとしてブラウザに届けなければならない。オーナーのほかの Web アプリは Cloudflare Workers で動いている。

## 比べた案

1. 1 つの PMTiles のアーカイブを Workers の静的アセットにする：ファイルは 1 つだが、静的アセットは `Range` のリクエストに 206 でなく 200 でファイル全体を返すので（[制限](https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/)）、PMTiles が読めない。
2. R2 の PMTiles を Worker のコードの後ろに置く：範囲の取得が効くが、動かして保守するバケット・バインディング・コードが増える。
3. `{z}/{x}/{y}.pbf` のタイルのディレクトリを Workers の静的アセットにする：配信の経路にコードが無いが、タイル 1 枚につき 1 ファイルがアセットのファイル数の上限に数えられる。
4. 1 つの GeoJSON のファイル：タイル化しないが、日本全体では大きすぎる。

## 決めたこと

案 3 にする。tippecanoe（mise の `conda:tippecanoe`、conda-forge の 2.79.0）が `--no-tile-compression` で、ズーム 12 までのタイルのディレクトリを書く。それより先は MapLibre がオーバーズームする。パスにはビルド ID を入れる：`tiles/<build_id>/{z}/{x}/{y}.pbf`。Worker の設定（`apps/web/cloudflare.config.ts`）は Web のビルドを `dist/` と一緒に配信し、`_headers` は `/tiles/*` に `Content-Type: application/x-protobuf` を設定し、SPA の `notFoundHandling` は使わないので、無いタイルには `index.html` ではなく 404 を返す。デプロイには `risu729/wrangler-deploy-action` v4 を使う。

## 結果

- 無料プランで Worker 1 つに置けるアセットのファイルは 20,000 個まで。CI はビルドのファイル数をこの上限と照らし、増えたときにいちばん効くのは最大のズームである。
- ビルドごとに新しいビルド ID を使うので、デプロイの間も古いタイルと新しいタイルが並んで置け、古いキャッシュを避けられる。
- デプロイには、risu729/infra で作成し、repo の Environment `production` に登録した Cloudflare の API トークンを使う（[CI・デプロイ・マージ](../delivery.md#デプロイ)）。

## 確かめ方

- CI はフィクスチャのビルドのファイルを数え、上限を超えると失敗する。定期のビルドも、デプロイの前に本物のビルドで同じことをする。
- [初回公開](../delivery.md#初回公開)の後、配信中のタイルが `application/x-protobuf` を返し、無いタイルが 404 を返すことを確認した。
