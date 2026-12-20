# データ

## 出典

| 出典 | 使い方 | ライセンス |
| --- | --- | --- |
| [OpenStreetMap](https://www.openstreetmap.org/copyright)、Geofabrik の抽出ファイル `asia/japan-latest.osm.pbf` | タイルとグラフの唯一の入力 | [ODbL](https://opendatacommons.org/licenses/odbl/) |
| `data/overrides.yaml` | OSM の上に重ねる、確かめた補正 | 出力と一緒に ODbL で公開する |
| [国土数値情報 鉄道データ（N02）](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-N02-2024.html) | 照合にだけ使い、中身は何も公開しない | CC BY 4.0 |
| [配線略図.net](https://www.haisenryakuzu.net/) | 照合と、補正に挙げる根拠に使い、何も写さない | CC BY 4.0（[規約](https://www.haisenryakuzu.net/about/kiyaku/)） |
| [OpenFreeMap](https://openfreemap.org/) の Positron スタイル | Web アプリの背景地図。表示のときに OpenFreeMap から読み込む | OSM から作られている。地図に「© OpenStreetMap contributors」を出す。サービスの保証は無い（[規約](https://openfreemap.org/tos/)） |

ほかでなく OpenStreetMap を使う理由は [ADR 0001](adr/0001-data-source-openstreetmap.md) にある。要するに、軌間と線路どうしの物理的な繋がり（分岐器での共有の node）の両方を持つ全国の出典は OSM だけである。N02 は旅客線だけで、貨物線・側線・軌間が無い。配線略図.net は座標の無い模式的な配線図で、ほとんどが関東の周り。Overture Maps は使わない。その線路のセグメントは軌間を `standard_gauge` か `narrow_gauge` にしか分けず、1067 mm と 1372 mm や 762 mm を見分けられない。

## OpenStreetMap の抽出ファイル

- 地域ごとのファイルではなく日本全体のファイルを使う。地域の抽出ファイルは境で繋がりを切る。ファイルは約 2.0 GB。
- 最初のビルドで抽出ファイルを落とし、その後のビルドは Geofabrik の [節度ある取得の案内](https://blog.geofabrik.de/index.php/2025/09/10/download-responsibly/) に従って `pyosmium-up-to-date` で更新する。これをするのが `railnet-pipeline update-extract`（[`osmfile.py`](../pipeline/src/railnet_pipeline/osmfile.py)）で、待っている差分がまだあるあいだ（状態 1）は更新を繰り返し、失敗した更新（ダウンロードの問題の状態 3 など）は 1 回やり直す。ファイル全体を落とし直すのは、ファイルが無いか読めないとき、または更新が失敗し続け、ファイルのデータが 90 日より古いとき（pyosmium-up-to-date はそれより古いファイルを更新しない）だけ。それ以外で更新が失敗したときは、キャッシュのファイルをそのままにして警告を出す。
- 入力の OSM のレプリケーションのタイムスタンプを出力に記録する（`graph.meta.json` と `latest.json` の `osm_timestamp`）。
- 抽出ファイル・そのレプリケーションの状態・生成物は決してコミットせず、CI はそれらを決して落とさない。

## 出力のライセンス

生成したタイルとグラフは OpenStreetMap から作ったデータベースで、ODbL で公開する。`data/overrides.yaml` もそのデータベースに混ぜるので ODbL で公開する。オーナー自身の表から作った補正も同じように公開する。どの地図の画面にも「© OpenStreetMap contributors」を出す。コードは MIT。

N02 と 配線略図.net の中身は再配布しない。配線略図.net の配線図に基づく補正は、そこから読み取った事実（たとえば 2 本の線路が繋がっていること）を、ページの URL を `source:` として記録する。これがサイトへの出典表示にもなる。配線図そのものは写さない。

## 補正

`data/overrides.yaml` は、OSM が誤っている所や足りない所を直す。項目は OSM の way ID、リニアモーターの線なら way の `name`、繋ぎ目なら node ID で指し、どの項目にも `source:` の URL（事業者の報道発表、配線略図.net のページなど）を付ける。項目で設定できるのは次のもの。

- `gauge`。
- `status`：`active` か `suspended`。
- `linear_motor`：way の項目では、`true` か `false` で linear_motor のフラグを立てたり消したりする。`name` の項目は `linear_motor: true` だけを取り、その `name` タグを持つ way と、その名前の路線の relation に入っている way すべてに印を付ける（[繋がり](connectivity.md#電化と駆動)）。
- `freight_only`：`true` で freight_only のフラグを立て、`false` で消す。
- `label`：OSM が名前を付けていない線路の名前で、地図で way の `name` が出る所に使う。`name` を持つ way や、名前のある `route=railway` の relation に入っている way に付けると、報告で問題として挙げる。運行の relation の名前より先に出るので（[繋がり](connectivity.md#名前)）、向きの付いた運行の relation の名前しか持たない線路にも付けられる。label は線路に名前を付けるだけで、孤立した線路のルールでは名前とみなさない（[繋がり](connectivity.md#孤立した線路)）。線路が何か（線路がある工場など）を公開の資料が示している所にだけ使う。
- `force_join`：物理的に 1 つの繋ぎ目である 2 つの node ID。
- `force_split`：物理的な繋ぎ目でない共有の node。そこでは何も繋がらない。通り抜ける way は、`split_ways` に挙げない限り続いたまま（[繋がり](connectivity.md#セグメント)）。

ファイルは YAML のリスト。各項目は対象をちょうど 1 つと、`http` か `https` の URL でなければならない `source:` を持つ。項目が不正なとき、way の 1 つのフィールドに違う値を設定する 2 つの項目があるとき、force-join と force-split の両方をされる node があるときは、ビルドが止まる。ビルドの報告には、何にも当たらないか何も変えない項目をすべて挙げ、そうした項目はビルドを失敗させる。当たるのは、抽出ファイルに無いか含める線路でない way（そうした way を補正で足せるのは `status` があるときだけ）、どの含める way もその路線の relation も持っていない `name` や、その way がすべてすでに `propulsion=linear_motor` を持つ `name`、OSM がすでに持っている値（`linear_motor` では、タグと `name` の項目がすでに与える値）、どの含める way も使っていない `force_join` の node、どの含める way も使っていないか、`split_ways` 無しで 1 本の way しか来ない `force_split` の node、`split_ways` が無く、すべての way が通り抜けて高さが違う `force_split` の node（すでに交差である。[繋がり](connectivity.md#セグメント)）、自分の node を通り抜けない `split_ways` の way。OSM が追いついた補正は、こうして取り除かれる。

```yaml
- way: 123456789 # or a list of way IDs
  gauge: "1067;1435" # millimetres, or monorail, agt, funicular, unknown
  status: suspended # active or suspended
  linear_motor: true
  freight_only: true
  source: https://example.com/press-release
  note: optional free text
- name: [都営地下鉄大江戸線] # or one name
  linear_motor: true
  source: https://example.com/linear-metro
- nodes: [111, 222]
  force_join: true
  source: https://example.com/track-diagram
- node: 333
  force_split: true
  split_ways: [444] # optional
  source: https://example.com/track-diagram
```

最初の項目は、国土交通省が挙げるリニアモーターの地下鉄 7 線（<https://www.mlit.go.jp/common/000219689.pdf>）を、2026-12-09 に OSM の API から読んだ way の名前で示す。OSM は 汐留連絡線（way 858821674）にも 都営地下鉄大江戸線 という名前を付けているので、これもリニアモーターの線路になり、大江戸線 は 浅草線 と出会う所でほかの線路と出会う。その先の項目はビルドの報告から選ぶ。たとえば OSM は青函トンネルの 1067 mm の側を 1 本の旅客線としてタグ付けしているので、三線軌条の区間に入る 1067 mm だけの way に補正で `freight_only: true` を設定するまで、貨物の線路を除いても繋がったままになる。フラグはブロック全体に効くので、三線軌条の way そのものにはフラグを付けてはならない。付けると 1435 mm の側も無効になる。この場合の繋がりの期待値のチェックは、それまで未確認とする。その後の項目は、全国の JR とほかの事業者の間の接続を、OSM ではなく配線図（配線略図.net）・事業者のページ・報道と照らして確かめた結果から来ている（オーナー、2026-12-09）。OSM が描いていない連絡線（丸の内 の 桜通線 から 鶴舞線 への連絡線）、OSM が数 m 手前で止めている線路（藤が丘・八尾・放出 の車両基地の線路）、OSM は描いているが埋まっている接続（基山 の 甘木鉄道）、無いか誤った軌間のタグ（桜通線、田原本線 の連絡線）、2020 年と 2024 年から列車が走っていないのに OSM が営業中としている 肥薩線 八代–吉松 と いすみ鉄道。最後の項目は、共通の軌間の無い線路どうしの繋ぎ目をすべて確かめた結果から来ている（[軌間の切れ目](#軌間の切れ目)）。放出 の項目の後の車両基地や操車場の繋ぎ目は、分かれた網を 1 つずつ配線図と照らした結果から来ている（オーナー、2026-12-10）。OSM は線路を線の数 m 手前で止めているので、どれもいちばん近い node（推定の点）で繋いだ。近鉄生駒鋼索線 の 2 つの `force_split` は、OSM が 1 本に繋いでいる 3 つのケーブルカー（宝山寺線 の並んだ 2 本と 山上線）を分ける。ケーブルカーの車両は自分のケーブルから離れないので、OSM で線路が触れていても別のケーブルカーには行けない（オーナーが 2026-12-18 17:47 UTC（12-19 02:47 JST）に指摘した）。

## 検証

- [`data/expected/hokkaido-tohoku.yaml`](../data/expected/hokkaido-tohoku.yaml) は、オーナーの 2022 年の網の表を 2026-12-09 の状態に直したもの（留萌本線 は無くなり、日高本線 は 苫小牧–鵡川 だけ、根室本線 は 滝川–富良野 と 新得–根室、北陸新幹線 は 敦賀 まで、津軽線 と 米坂線 の休止区間）から作り、定期のデータビルドで本物のビルドのたびに照らす。そのチェックは、既定のルールかチェックが指定するルールのもとで、名前を挙げた線や駅が 1 つの網にある（`same`）、別の網にある（`different`）、有効な線路に届かない（`absent`）ことを確かめる。[`data/expected/kanto.yaml`](../data/expected/kanto.yaml) は、大江戸線 が既定では 汐留連絡線 を通って 浅草線 と繋がり、`splitLinear` では分かれること、宇都宮（直流）と 白河（交流）の 東北本線 が `powerMode: current` で分かれることを確かめる。[`data/expected/linear-motor.yaml`](../data/expected/linear-motor.yaml) は、各リニアモーターの線が `splitLinear` で 1 つの網のままであることを確かめる。長堀鶴見緑地線 と 仙台 の 東西線 は、OSM で 2 本の線路が繋がっていないので `unverified: true`。[`data/expected/chubu.yaml`](../data/expected/chubu.yaml)・[`data/expected/kinki.yaml`](../data/expected/kinki.yaml)・[`data/expected/chugoku-shikoku.yaml`](../data/expected/chugoku-shikoku.yaml)・[`data/expected/kyushu.yaml`](../data/expected/kyushu.yaml) と `kanto.yaml` の後のほうの項目は、地域ごとに、私鉄・第三セクター・地下鉄の各線が JR やほかの事業者の線路と出会うかを確かめる。どのチェックも、照らした外の資料を挙げるか、見つからなかったと書く。資料で決まらないチェックは `unverified: true` にする。ja.wikipedia しか文字の資料が無い、配線図が駅の改築より古い、資料が見つからない、資料と OSM が食い違う、のいずれかのとき。2022 年の表の接続でまだ確かめていないもの（岩手開発鉄道 と、ファイルに書いたほかのもの）は `unverified: true` で、JR貨物 の駅 秋田港 も同じ。その近くの線路は既定のルールでどの網にも届かない（オーナー、2026-12-09 17:02 UTC（12-10 02:02 JST）：駅名はそれほど大事でない）。これらは報告に出るが、ビルドを失敗させない。`same` のチェックには、線の参照ごとに有効な長さの 95% 以上が共通の網にあることも要るので、線の両端が同じ網にあっても線の途中が切れていれば失敗する。ほかの網ごとに合計 1 km 未満の線の切れ端は無視し、それより長いものは報告する。駅の参照は、近くの線路のうち 1 本が網にあればよい。駅の半径の中をほかの線がよく通るため。`absent` のチェックは、参照がまったく見つからないと失敗する（そうしないと綴りを誤った名前が通ってしまう）。ただし `allow_missing: true` を設定したものは除く。廃止区間のチェックはそうしている。
- 駅の参照は点で位置を決め、その点から `station_radius_m` 以内の線路をその駅の線路とする。点は、参照の bbox の中にあるその名前の次のもののうち、最初に見つかったもの。駅の OSM の node。無ければ、`railway=station|halt` か（鉄道の手段の）`public_transport=station` の付いた閉じた way とマルチポリゴンの重心。それも無ければ、その名前の `landuse=railway` の範囲の重心。範囲は node のそばに点を足さない。大きな駅の重心はほかの線の近くに来ることがあるため。貨物駅には、こうした範囲だけで描かれているものがある（仙台北港、[way 1498023093](https://www.openstreetmap.org/way/1498023093) など）。これらの点はチェックのために線路を見つけるだけで、描かず、グラフも変えない。OSM が名前をまったく付けていない駅は、`{station: <label>, at: [lon, lat], source: <URL>}` として点を直接与える。`source` の URL は座標の根拠で（事業者や官公庁のページ。そうしたページに座標が無いときだけ ja.wikipedia を使い、チェックの `note` にそう書く）、点は参照の bbox の中になければならない。名前で探さなくても、チェックには点から半径の中に本物の線路が要る。最初の本物のビルド（[issue 10](https://github.com/risu729/railnet/issues/10)）で 酒田港・石巻港・仙台北港・仙台埠頭 の駅の node が見つからなかったのが、この 2 つの方法がある理由である。形式は [`expected.py`](../pipeline/src/railnet_pipeline/expected.py) に書いてあり、見る人のルールの Python の参照実装（[`rules.py`](../pipeline/src/railnet_pipeline/rules.py)）がこれを評価する。
- CI は `tests/fixtures/` の小さな合成の OSM のフィクスチャだけでパイプラインを動かす。`mini.osm` と `overrides.yaml`・`expected.yaml`。
- どのビルドも `build/railnet/report.md` と `build/railnet/report.json` を書く。中身は次のとおり。セグメント・ブロック・リンクの数。種別と状態ごとの長さ。`gauge` の無い線路の長さ（推定できたものと unknown に分け、unknown の way も挙げる）。読めなかった `gauge` の値と、収まる 32 個を超えた軌間のキーと、その way。出どころ（タグ・推定・unknown）ごとと、キーごとの電化の長さ、unknown の way、読めなかった電化のタグと、収まる 32 個を超えたキーと、その way、名前ごとのリニアモーターの線路の長さ。転車台で、またはほかの線路から 2 m 以内で自動で繋いだ way の端（[繋がり](connectivity.md#自動で繋ぐ所)）。既定で隠す孤立した線路の範囲と、その名前・長さ・いちばん長い way（[繋がり](connectivity.md#孤立した線路)）。既定のルールで 1 km 未満のすべての網（200 個まで、長い順）と、その軌間とその出どころ、種別、フラグ、1 つの点、いちばん長い way。ほかの線路の辺から 5 m 以内にありながら node を共有していないレールの端（すでに node を共有している way は飛ばす。近い順）。別の網の線路から 50 m（`GAP_M`）以内で止まっているレールの端（既定のルールに孤立した線路を有効にしたもの（`includeIsolated`）で、出会える軌間のキーどうしだけ。同じキーか、一方が unknown で他方が鉄のレール。網の組ごとにいちばん近いもの。近い順で、件数で切らず全部挙げる）。これは OSM の繋ぎ忘れか本当の分離のどちらかなので、1 件ずつ配線図などで確かめ、繋がっていれば `force_join` の補正を足す。分かれていて線名か駅名で書けるものは `data/expected/` の `different` のチェックを足す。報告は確かめたかどうかを区別しないので、分かれている組は繋がない限り毎回挙がる（オーナー 2026-12-10 12:28 UTC（21:28 JST）「前の確認再確認してやり直して」。それまでの点検は名指しの所と 5 m 以内しか見ず、10〜30 m 離れた車両基地や留置線を見落とした）。`railway=railway_crossing` 無しで 2 本の way が通り抜け合う共有の node。高さの違う way が通り抜け、交差として扱う共有の node。まっすぐ続く相手の無いまま平面交差で終わる way。何にも当たらないか何も変えない補正。貨物専用の専用線（`usage=industrial`・専用線、貨物専用の `service=siding`・`yard`・`spur`・`crossover`。地図での名前で挙げ、線の relation の中では線の名前になる）のうち長い 50 個の名前と、その長さと網、名前の無いものの長さ。既定のルールで長い 30 個の網と、それぞれの軌間と長い 8 個の名前。繋がりの期待値の結果。共通の軌間の無い線路どうしの繋ぎ目（[下](#軌間の切れ目)）。前回のビルドとの網ごとの長さの差。
- どのビルドも `build/railnet/networks.json` も書く。既定のルールでの各網と、その名前・長さ・網の中の OSM の way の ID。次のビルドはこれと比べる（`--previous <networks.json>`）。各網を、もう一方のビルドの網のうち、共通の way の割合（共有する way を、両方の網の way の和集合で割ったもの）がいちばん高い網と組にするので、名前の変わった網も同じ網のままで、名前が同じ 2 つの網は分かれたまま。長いほうが 20 km 以上あり、長さが 10% より大きく変わった組はビルドを失敗させる（`--min-network-km`・`--max-network-change`）。分かれたり合わさったりしたときは、小さいほうの部分がもう一方の側の網全体と組になって失敗し、共有する way の無い 20 km 以上の網はどれとも組にならない（0 km）。まだある長い網のそばで現れたり消えたりする 1 km 未満の断片（自分だけの網と組になる）は無視し、挙げない。way の一部が別のブロックにあると、way は複数の網に入りうるので、そうした断片は長い網と組になる。これで、1 km 未満の部分が長い網から分かれたり、長い網に合わさったりしてもよくなる。長い網が断片に縮んだり断片だけを残したりしたときと、断片が伸びたときは、これまでどおり失敗する。`--accept-changes` を付けると、変化は報告するがビルドを失敗させない。予定どおりの大きな変化（新しい線、直した繋ぎ目）はこうして受け入れ、受け入れたビルドが次の基準になる。チェック・比較・補正のどれかが失敗するとビルドは状態 1 で終わり、`tiles` は `latest.json` を書かず、何も公開しない。

## 軌間の切れ目

軌間の切れ目は、軌間を共有しない 2 本の way が（補正と軌間の推定の後で）繋がり、そこに両方と軌間を共有する 3 本目の way が無い OSM の node である。三線軌条の way が 2 つの軌間に分かれる所では、三線軌条の way がそれぞれと軌間を共有するので、切れ目ではない。切れ目を越えて走る車両は無いので、切れ目はほとんどいつも OSM の誤りである。交差するが 1 つの高さで node を共有している 2 本の線（高さの違う way の共有の node は交差。[繋がり](connectivity.md#セグメント)）、分岐器としてタグ付けされた平面交差、側線の誤った `gauge` のタグ（`1676`・`1000`・`914`、1067 mm の駅の中の 1435 mm）、1 つの軌間で描かれた三線軌条、軌間を推定できない `gauge` タグの無い way（`unknown` は `unknown` とだけ繋がる）。本物の切れ目はまれで、軌間変換装置や台車の交換場くらいである。自動の接続が足した点（負の node ID で、ビルドごとに変わる）の切れ目は挙げられないので、補正で直す。

チェックは、1 つの軌間の短い網の端も切れ目として数える。ある軌間のレールが終わり（その繋ぎ目のほかの way にその軌間が無い。`railway=railway_crossing` の node ではまっすぐ通り抜ける way だけを数える）、それと別の本物の軌間を共有する way が続く node で、その軌間の網を `per` モードと同じようにすべてのブロックで数えると 20 km より短いもの（[`graph.py`](../pipeline/src/railnet_pipeline/graph.py) の `SHORT_GAUGE_NETWORK_KM`）。こうした本物の線路もある。1067 mm のレールが車止めで終わる三線軌条の短い線路などである。しかしこの種の短い網は、三線軌条の線路のうち 1 本の way が 1 つの軌間だけでタグ付けされて切れたものであることのほうが多い。六浦 の 京急逗子線（way 154860289）は三線軌条の way の間で 1435 mm とタグ付けされていて、総合車両製作所横浜事業所 の 1067 mm の線路を、JR の網でなく 3.5 km の独立した網にしていた。オーナーは 2026-12-10 04:12 UTC（13:12 JST）にこれを指摘し、04:19 UTC（13:19 JST）に、こうした誤りをまとめて見つけるよう求めた。それより長い網は外す。大きな網にはどれも、奥羽本線 の三線軌条の区間のように、ある軌間のレールが三線軌条で終わる所があり、2 つに切れた大きな網は繋がりの期待値のチェックに出てくる。切れた所で同じ軌間の分岐があると、その軌間が続いているとみなすので、そこでは短い網のもう一方の端でだけ切れ目が見つかる。報告はこうした項目に、そこで終わる短い網それぞれの軌間と長さを書き、ほかと同じく `gauge_breaks` に挙げる。

どのビルドも報告に切れ目を、node・点・way とともに挙げる。どの切れ目も、補正と同じように外の資料で決着させなければならない。誤りは `data/overrides.yaml` で直し、本物は [`data/expected/gauge-breaks.yaml`](../data/expected/gauge-breaks.yaml) の `gauge_breaks` に node ID・名前・`source` とともに挙げる。`unverified: true` は、資料で決着しない切れ目に付ける。模式的な配線図ではどの way かが分からない三線軌条などである。直しも挙げもしていない切れ目はビルドを失敗させ、挙げた node がもう切れ目でないときも失敗させる。だから OSM の新しい誤りは次のビルドに出てきて、OSM が追いついた項目は取り除かれる。オーナーは 2026-12-10 02:30 UTC（11:30 JST）に、こうした所を OSM 任せにせず 1 つずつ資料で確かめるよう求めた。2026-12-09 21:20 UTC（12-10 06:20 JST）の OSM データのビルドの 77 個の切れ目は、すべてその日に、配線略図.net の配線図・事業者のページ・報道と照らして確かめた。

## 2026-12-09 時点で未確認のこと

設計を書いた環境から OSM のデータを読めなかったので、次のことは最初の本物のビルドで確かめる。

- `gauge` の無い線路の割合。ほとんどは側線にあると見込んでいる。
- ゴムタイヤの方式（札幌市営地下鉄、AGT の線）がどうタグ付けされているか、`rubber_tyres=yes`・`tyres=rubber`・`wheels=rubber` でそれらが見つかるか、補正で `gauge: agt` を設定しなければならないか（札幌市営地下鉄 は `gauge=1067` とタグ付けされているので、2026-12-10 に補正でその way を `agt` にした）。
- `data/expected/hokkaido-tohoku.yaml` の駅と線の名前が OSM の名前と合っているか（[run 48355064914](https://github.com/risu729/railnet/actions/runs/48355064914) では、名前が見つからずに失敗した止めるチェックは無かった）と、秋田港 の近くの線路が既定のルールでどの網にも届かない理由（おそらく `railway=disused`）。
- 仙台北港 の範囲（[way 1498023093](https://www.openstreetmap.org/way/1498023093)）の重心と、酒田港・石巻港・仙台埠頭 の `at` の点が、その線路から `station_radius_m` 以内にあるか。ja.wikipedia から取った 仙台埠頭 の点が、約 0.4 km 離れた 仙台港 の線路だけでなく 仙台埠頭 の線路を見つけるか。
- 三線軌条の線路（青函トンネル、奥羽本線）が `gauge=1067;1435` とタグ付けされているか。
- 東北新幹線 と 東海道新幹線 の線路が 東京駅 で繋がっているか。
- 次の線が JR の線路と繋がるか。津軽鉄道、弘南鉄道、福島交通、岩手開発鉄道、秋田内陸縦貫鉄道（鷹ノ巣 で）。
