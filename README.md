# railnet

日本の線路を、物理的に繋がっている「網」ごとに色分けして見る地図。

**公開先: [railnet.takuk.me](https://railnet.takuk.me)**（デプロイの準備中。
[PR #9](https://github.com/risu729/railnet/pull/9) が入るまで開けない）

## できること

- 線路が繋がっている範囲を、網ごとの色で日本全体の地図に描く。
- 何を「繋がっている」とみなすかを画面で選べる。軌間（軌間ごと・三線軌条で重なる網を
  繋ぐ・軌間を問わない）、電化（問わない・直流／交流／非電化・電圧と集電方式まで）、
  リニアモーターの線、休止区間・貨物専用線・側線や車両基地・路面電車・展示や孤立した線路を
  含めるか。網の計算はブラウザの中で行う。
- 同じ車両がその先へ行けない境目に ▲ を出し、押すと理由（軌間・電化・リニアモーター）が
  分かる。
- 線路を押すと、その網の総延長・軌間と、線路の種別・電化・保安装置が分かる。
- 選んだ規則は URL に入るので、同じ表示をリンクで渡せる。

## しくみ

```mermaid
flowchart LR
  osm[OpenStreetMap<br>日本の抽出] --> pipeline[パイプライン<br>pipeline/]
  overrides[data/overrides.yaml<br>出典つきの補正] --> pipeline
  pipeline --> tiles[ベクトルタイル]
  pipeline --> graph[接続のグラフ<br>graph.bin]
  tiles --> worker[Cloudflare Workers<br>静的アセット]
  graph --> worker
  worker --> web[ブラウザ<br>規則に従って網を計算]
```

- 線路の形は [OpenStreetMap](https://www.openstreetmap.org/copyright) から取り、
  `data/overrides.yaml` の補正（どれも出典つき）を混ぜる。
- `pipeline/`（Python・pyosmium・tippecanoe）が線路のタイルと接続のグラフを作る。データの
  ビルドは GitHub Actions で毎週動く。
- `apps/web/`（Vite・React・TypeScript・MapLibre）がグラフを読み、選んだ規則で網を
  Web Worker で計算して地図を塗る。

## 開発

mise で道具を揃える。詳しくは [docs/development.md](docs/development.md)。

```sh
mise trust
mise install --locked
mise run //apps/web:dev   # 開発用のサンプルデータで Web アプリを起動
mise run check            # CI と同じチェック
```

## 文書

- [文書の一覧](docs/README.md)
- [繋がりの決め方とグラフの形式](docs/connectivity.md)
- [データの出典とライセンス](docs/data.md)
- [開発](docs/development.md)
- [Web アプリ](docs/web.md)
- [CI・デプロイ・マージ](docs/delivery.md)
- [エージェント向けの決まり](AGENTS.md)

## 不具合・データの誤り

[issue](https://github.com/risu729/railnet/issues/new/choose) から、不具合・線路の
データの誤り・要望のテンプレートを選んで書く。データの誤りは、OSM の way ID か場所と、
根拠になる出典の URL を添える。

## ライセンス

コードは [MIT License](LICENSE)。生成したタイルと接続のグラフは OpenStreetMap から
作ったもので、`data/overrides.yaml` と一緒に
[Open Database License（ODbL）](https://opendatacommons.org/licenses/odbl/) で公開する。
地図データ © OpenStreetMap contributors。
