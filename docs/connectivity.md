# 繋がりの決め方とグラフの形式

この文書はパイプライン（`pipeline/`）と Web アプリ（`apps/web/`）の間の約束である。変えるときは、両側とこの文書を同じ PR で変える。設計と比べた案は [ADR 0002](adr/0002-client-side-connectivity-rules.md) にある。

## 含める OSM の way

- `railway=rail`・`narrow_gauge`・`subway`・`light_rail`・`tram`・`monorail`・`funicular`（ケーブルカー）。`railway:preserved=yes` の線路（と古い形の `railway=preserved`）は営業中の線路とみなす。
- `railway=disused` と、ほかの `railway` の値の無い way の `disused:railway=<one of the kinds above>`（上の種別のどれか） は、状態を休止にする。OSM の disused は、レールがまだ残っていることを表す。`disused:railway=platform` などと、`railway=abandoned` も付いた way は含めない。`end_date` が OSM データの日付以前の disused の線路は、レールが残っている廃止された線とみなし、これも含めない。札沼線 北海道医療大学–新十津川（`end_date` は最終運行日）がその例。`end_date` がそれより後なら、これから廃止される線である。2027-04-01 の廃止まで休止の 久留里線 久留里–上総亀山 は休止のまま残る。OSM には廃止だけを表すタグが無いので、ビルドの報告にそうした線を名前と日付ですべて挙げ、休止なだけの線は `status` の補正で戻す。
- `data/overrides.yaml` が足したり変えたりする way（[データ](data.md#補正)）。補正で way を足せるのは、`railway` か `disused:railway` のキーがあるときだけ（たとえば、レールが残っている `railway=abandoned` の線路）。足した way の種別は、ライフサイクルのタグがほかの種別を示さない限り `rail` になる。

含めないもの：`construction`・`abandoned`・`razed`・`proposed`・`miniature`、トロリーバス、索道。

## セグメント

セグメントは、OSM の線路の way の、接続の node と node の間の一片である。2 つのセグメントが node で繋がるのは、その node が本当の繋ぎ目のときだけ。線路が続く共有の node か、分岐器である。`railway=railway_crossing` の node（平面交差）は決して繋ぎ目にならない。立体交差は OSM で node を共有しないはずだが、共有しているものもある。そこにあるすべての way が通り抜け、そのうち 2 本が別の高さにある共有の node は、`railway=railway_crossing` の node として扱う。2 本の way が別の高さにあるのは、`layer` の値が数として違い、一方が `bridge` か `tunnel` にあって他方がそうでないときである（`tunnel=building_passage` と `tunnel=avalanche_protector` は地上の高さとみなす）。どちらも隧道にある 2 本と、どちらも橋にある 2 本は、同じ高さとみなす。地下鉄の分岐では、繋がっていても線路の `layer` のタグがよく違うため。way がその node で終わっているときは、高さにかかわらず node は繋ぎ目のまま。分岐器か、橋や隧道の端であり、そうした way の高さのタグは付け方が違うだけのことが多い（地下鉄の側線や連絡線）。ビルドの報告にはこうした node を挙げ、この規則を繰り返すだけの `force_split`（すべての way が通り抜け、高さが違う）は、何も変えない補正として挙げる。

パイプラインは、含める way を、含める 2 本の way（か閉じた way の両端）が共有するすべての node で分ける。共有の node では、次を除いてすべてのセグメントの端が繋がる。

- `railway=railway_crossing` の node では、way はまっすぐ通り抜ける向きにだけ続く。node を通り抜ける way は両側が繋がったまま。そこで終わる way は、いちばんまっすぐ続く腕（30° 以内）と組にするので、交差の所で 2 本の way に分かれた線は繋がったまま、交差する線は別のままになる。腕の向きは node から腕に沿って 15 m の点までで測るので、短く折れた最初の辺では決まらない。まっすぐ続く相手の無いまま交差で終わる way は、ビルドの報告に挙げる。
- 補正の `force_split` の node では、何も繋がらない。そこで終わる way はどれとも繋がらない。node を通り抜ける way は、その項目の `split_ways` に挙げられていない限り続いたまま。挙げられた way は、ほかの way がその node に来ていなくても node で切る。交差でもあり `force_split` でもある node は `force_split` に従う。
- `force_join` の補正は、2 つの node ID を 1 つの node にする。

### 自動で繋ぐ所

OSM では、側線や車両基地の線路が、分かれる元の線の数 m 手前で止まっていたり、扇形庫の線路が、それ自体は線路でない転車台で終わっていたりすることがよくある。パイプラインは補正の後で次の繋ぎ目を足し、それぞれをビルドの報告に挙げる。

- 転車台と遷車台：`railway=turntable` か `railway=traverser` の輪郭の中か、そこから 2 m 以内にある、含める way の途切れた端を 1 つの node にする。転車台の上の車両は、そこで終わるどの線路にも行ける。
- 途切れた端：ほかの含める way と共有していない way の端を、2 m（`SNAP_M`）以内のいちばん近いほかの線路に繋ぐ。2 本の way は同じ高さ（`layer` が等しく、`bridge` の有無と `tunnel` の有無がそれぞれ同じ）で、`gauge` のタグがどちらにもあるときは軌間を共有していなければならない。モノレール・ゴムタイヤの線路・ケーブルカーは同じ種類どうしだけを繋ぐ。線路の中心がここまで近づくのは、一方の線路が他方に合流する所だけで、並ぶ線路は路面電車でも 3 m ほど以上離れている。相手の way の node から 0.5 m 以内に来る端はその node に繋ぎ、それ以外では、その点で相手の way に新しい node（負の ID で、OSM の node ではない）を足す。
- どちらの規則も、`railway=railway_crossing` か `force_split` の node、または別の高さの way が通り抜ける node（[セグメント](#セグメント)）である way の端には触れず、そうした node から 5 m 以内の端は寄せない。そこで何が繋がるかは、交差と補正の規則だけで決まる。

ほかの線路から 5 m 以内で繋がらないままのレールの端も、ビルドの報告に挙げる。

セグメントには次の属性がある。

| 属性 | 値 |
| --- | --- |
| gauges | 軌間のキーの集合。`meta.gauges` に対するビットマスクで持つ |
| powers | 電化のキーの集合。`meta.powers` に対するビットマスクで持つ |
| kind | `rail`・`narrow_gauge`・`subway`・`light_rail`・`tram`・`monorail`・`funicular` |
| status | `0` 営業中、`1` 休止 |
| flags | ビットマスク：`1` freight_only、`2` siding、`4` linear_motor、`8` isolated |

### 軌間のキー

- ミリメートルで表した軌間の文字列：`"1067"`・`"1372"`・`"1435"`・`"762"`・`"1000"` と、ほかに見つかった値。
- 鉄の車輪と鉄のレールでない方式の擬似的な軌間：`"monorail"` と `"agt"`（札幌の地下鉄のようなゴムタイヤの地下鉄を含む、ゴムタイヤの案内軌条）。そして、ケーブルで引く車両はレールの軌間にかかわらずほかの線路に乗り入れないので `"funicular"`。
- `"unknown"`。`"unknown"` とだけ繋がる。

`gauge=1067;1435` は両方のビットを立てる。`1067 mm` や `standard`（1435）のような値も読む。パイプラインが読めない値（`1,067` や `narrow`、`1067;foo` の読めない部分）は無視し、ビルドの報告に way と元の値を挙げる。`railway=monorail` は常に `"monorail"`、`railway=funicular` は常に `"funicular"`。`rubber_tyres=yes`・`tyres=rubber`・`wheels=rubber` は way を `"agt"` にする。補正はどの軌間のキーでも設定できる。`meta.gauges` には数の軌間を小さい順に並べ、続けて `"monorail"`・`"agt"`・`"funicular"`・`"unknown"` を並べる。ビットマスクに入るキーは 32 個まで。それより多いときは、線路の長さがいちばん短い数の軌間から、収まるまで `"unknown"` にし（`"unknown"` に 1 ビット残す）、ビルドの報告に挙げる。

読める `gauge` の無いセグメントは、繋がっている隣から一意に決まるときはその軌間を取る。決まらなければ `"unknown"` にし、ビルドの報告に挙げる。`gauge` の無いセグメントが繋がって続くときは、隣がすべて同じ集合ならその集合を、そうでなければ隣のすべてに共通する 1 つの軌間を取る。隣が無いか共通のものが無ければ `"unknown"`。数えるのは鉄のレールの隣だけ。軌間に `"monorail"`・`"agt"`・`"funicular"`・`"unknown"` を含む隣は無視するので、鉄のレールがモノレール・ゴムタイヤの線・ケーブルカーから擬似的な軌間を受け取ることは無い。

### フラグ

- `1` freight_only：旅客営業の無い線の `usage=freight` か `usage=industrial`、または事業者が JR貨物 か 臨海鉄道。パイプラインは「旅客営業が無い」を「旅客の路線の relation（`route=train`・`subway`・`light_rail`・`tram`・`monorail`・`funicular`）に入っていない」と読み、事業者は `operator` の `日本貨物鉄道`・`JR貨物`・`臨海鉄道` で見分ける。補正の `freight_only: true` と `false` で、このフラグを立てたり消したりする。
- `2` siding：`service=siding`・`yard`・`spur`・`crossover`、または私有の側線の `usage=industrial`。`usage=industrial` の way は専用線なので、siding と freight_only の両方が付く。
- `4` linear_motor：リニアモーターで走る車両の線路（[下](#電化と駆動)）。
- `8` isolated：営業している線の一部でない線路（[下](#孤立した線路)）。

### 電化と駆動

設計と比べた案は [ADR 0004](adr/0004-vehicle-compatibility.md) にある。

電化のキーは `electrified`・`voltage`・`frequency` から読む。

- `frequency=0` なら `dc:<volts>:<supply>`（たとえば `dc:1500:contact_line` や `dc:600:rail`）、それ以外は `ac:<volts>:<hertz>:<supply>`（たとえば `ac:20000:50:contact_line`）。volts は電圧、hertz は周波数、supply は集電方式で、集電方式は `electrified` の値で、`contact_line`・`rail`・`4th_rail`・`ground-level_power_supply` のどれか。
- `frequency` の無い `voltage` は、3000 V までなら直流とする。それを超えると電化は読めないものとする。
- 3 つのタグの `;` 区切りの項目は 1 つずつ組になり（項目が 1 つのタグはすべてに当てはまる）、それぞれ 1 つのキーになる。項目の数が違うリストは読めないものとする。
- `electrified=no` は `none`。`electrified` の無い way や、タグが読めない way（`electrified=yes`、`voltage` が無い、数でない値）は、軌間が無いときと同じように、繋がっている隣からキーを取る。`unknown` の隣は無視する。決まらないものは `unknown` にし、ビルドの報告に way と読めないタグを挙げる。
- `meta.powers` には、直流を電圧の順に、続けて交流を電圧と周波数の順に、最後に `none` と `unknown` を並べる。ビットマスクに入るのは 32 個まで。それを超えると、線路の長さがいちばん短いキーから `unknown` にする。

way がリニアモーターの線路（linear_motor のフラグ）になるのは、`propulsion=linear_motor` があるとき、`name` か、way が入っている路線の relation の名前が `data/overrides.yaml` の `name` の項目に挙げられているとき、または way の補正が `linear_motor: true` を設定するときである。このどれでもなく、旅客の路線の relation に入っている way はリニアモーターの線路でない。残り（どの旅客の路線にも入っていない車両基地・側線・連絡線）は、繋がって続く範囲ごとに、分かっている隣がすべてリニアモーターの線路ならリニアモーターの線路とし、そうでなければそうしない。

### 孤立した線路

`8` isolated のフラグ。OSM は、博物館や展示の線路、遊園地の乗り物、廃止された線に残ったレールを普通の `railway=rail` として描き、線路の上にそれを見分けるものは何も無い。また、誤った `gauge` のタグや、休止区間で営業中のまま残った駅の線路は、既定のルールでどこにも繋げない短い線路を残す。そこでパイプラインは、既定のルールで繋がる範囲を見る。含めるセグメントを、両方が同じ軌間と同じ状態を持つすべての繋ぎ目で、電化やフラグにかかわらず繋ぐ。営業中の範囲が営業している線の一部になるのは、次のどれかのとき。

1. その範囲が持つ路線の relation（`route=railway`・`train`・`subway`・`light_rail`・`tram`・`monorail`・`funicular` で、名前のあるもの。relation は名前ではなく OSM の ID で見分ける）について、その relation のいちばん長い営業中の範囲と軌間を共有し、軌間を問わない営業中の線路でそこへ届く。
2. 操車場・側線・ほかの `service` の線路でなく、`usage=main` か `branch` であるか、ケーブルカーであるか、名前のある保存鉄道や観光鉄道（`usage=tourism`・`railway:preserved=yes`・`railway=preserved` のいずれかで `name` があるもの。京都鉄道博物館 の SLスチーム号 など）である way を持ち、規則 1 が成り立たない路線の relation を持たない。博物館の名前の無い展示線や構内の線路は、そうした way ではない。
3. ほかの線路とまったく繋がらず、`usage=industrial`・`freight`・`military` の way を持ち、規則 1 が成り立たない路線の relation を持たず、分岐器（自分のセグメントが 3 つ以上集まる繋ぎ目。地図にある転車台や遷車台で作った繋ぎ目は数えない）か、`service` の線路でないか名前のある、上のような way を持つ。製鉄所の線路網のような独立した私有の鉄道は、OSM がすべての線路を側線としてタグ付けしていても網になる。分岐器も名前も無い側線・操車場・引込線の線路はそうならない。それは、使う先から切り離された構内の線路で、遷車台でしか繋がらない車両基地の線路などがその例である。
4. 路線の relation を持たず、繋がる営業中の範囲のうち営業している線の一部であるものが、合わせてその範囲の軌間をすべて持つ（三線軌条の引込線から分かれる 1435 mm の操車場の線路や、1067 mm と 1435 mm の線が出会う所の二重軌間の構内の線路。軌間の組が違うので同じ範囲にならない）。この判定は、こうして線の一部になった範囲からも続ける。休止の範囲から届くものは数えない。

休止の範囲が営業している線の一部になるのは、軌間を共有して営業している線と繋がるときで、だから 休止区間 のスイッチは線の休止区間を表示できる。ほかの範囲はすべて孤立のフラグを付ける。これに当たるのは、ほかで残った線の線路（休止中の 肥薩線 の途中で営業中として描かれた短い範囲）、線と違う軌間でタグ付けされた短い線路や、分かれる元の線と違う軌間の専用線、三線軌条の駅にある 2 つの軌間の名前の無い側線のうち、繋がる線が片方の軌間しか持たないもの（もう片方の軌間で小さな網ができてしまう）、休止区間を通ってしか届かない営業中の線路、どの線にも届かず私有の鉄道でもない線路（車両基地の遷車台のレール、建物の中の車両基地の線路、遊園地の乗り物など）である。

分かっている限界：規則 4 は新しい網を作らないが、営業している線の一部である二重軌間の範囲が、どの線にも届かない側の軌間を持つとき（1067 mm だけの線の relation に入った三線軌条の引込線の 1435 mm など）、その軌間の小さな網には、そこから分かれる範囲も加わる。線の途中でほかの軌間のタグが付いた way は、それだけで孤立し、すき間を残す。全線が休止なのに、営業中として描かれた短い範囲が残っている線は、その範囲を残す（それが relation のいちばん長い営業中の範囲になるため）。独立した線で、way を 1 本だけほかの線の relation に入れているものは、その線に届かないと孤立する。ビルドの報告には孤立した範囲を長さとともに挙げ、既定のルールで 1 km 未満のすべての網を、軌間・種別・way とともに挙げるので、路線の relation を失った本物の線はそこに出てくる。

## ブロックとリンク

ブロックは、本当の繋ぎ目で繋がり、属性の組（gauges・powers・kind・status・flags）が同じセグメントの、それ以上広げられない集まりである。どのルールでも、ブロックは全体が有効か全体が無効で、中では繋がっている。

リンクは、本当の繋ぎ目の node で接する別々の 2 つのブロックの、順序の無い組である。リンクは（小さい番号、大きい番号）の形で 1 回だけ、並べて持つ。

ブロックの番号は、各ブロックのいちばん小さい OSM の way ID の順にするので、同じ入力から作り直すと同じ番号になる。

### 名前

各 way は、次の名前のうち最初にあるものを名前にする（同じ段に複数あれば辞書順で最初のもの）。`route=railway` の relation（路線）の名前、way の `name` タグ（無ければ補正の `label`）、運行の relation（`route=train`・`subway`・`tram`・`light_rail`・`monorail`・`funicular`）の名前。relation が名前のある `route_master`（`route_master` の値が上の種類のどれか）に入っていれば、relation の名前の代わりにその `route_master` の名前を使う（複数あれば辞書順で最初のもの）。タイルの地物は way の名前を持ち、各ブロックには、ブロックの way の名前のうち長さをいちばん多く占めるものを付ける。繋がりの期待値のチェックは、これと別に、way の `name`（か `label`）と、way が入っているすべての relation そのものの名前で線を探す（[検証](data.md#検証)）。

この順にしたのは、relation の名前に向きや種別が入っていることが多いため（オーナー 2026-12-18 18:07 UTC（12-19 03:07 JST）に決定）。それまでは運行の relation の名前を way の `name` より先にし、ブロックの名前もブロック全体で空でない最初の段から選んでいた。そのため ビルド `20261214T212121Z-1d94b000` では、ブロックの名前 1,444 個のうち 358 個が `[（(](上り|下り)[）)]|=>|→|->|⇒` に当たり（ブロックの長さで約 2,932 km）、米坂線 は `route=train` の [relation 9090180](https://www.openstreetmap.org/relation/9090180)「JR米坂線（上り）」の名前で出ていた。その way（[way 24370804](https://www.openstreetmap.org/way/24370804) など）の `name` は `JR米坂線` で、relation は [route_master 9090181](https://www.openstreetmap.org/relation/9090181)「JR米坂線」に入っている。`route=railway` の relation にも向きのあるものがある（[relation 9069205](https://www.openstreetmap.org/relation/9069205)「水郡線（上り）」。[route_master 9069209](https://www.openstreetmap.org/relation/9069209)「水郡線」に入っている）。way ごとに名前を決めてからブロックの名前を選ぶのは、名前の付いた短い側線が、運行の relation しか持たない長いブロック全体の名前にならないようにするため。`route_master` の名前にも向きが入っていることがあり（はこだてライナー の [route_master 16121670](https://www.openstreetmap.org/relation/16121670)）、そうした名前はそのまま出る。同じ属性で繋がる別々の線は 1 つのブロックになるので（米沢–今泉 の 米坂線 と 山形鉄道フラワー長井線 など）、ブロックの名前は網の代表の名前と報告に使い、Web アプリで押した線路には地物の名前を出す（[Web アプリ](web.md)）。

## ルール

見る人が次のルールを選ぶ。括弧の中が既定値。

| ルール | 値 |
| --- | --- |
| `gaugeMode` | `per`（既定）か `dual` |
| `includeSuspended` | `false` |
| `includeFreight` | `true` |
| `includeSidings` | `true` |
| `includeTram` | `true` |
| `includeIsolated` | `false` |
| `powerMode` | `any`（既定）・`current`・`system` |
| `splitLinear` | `false` |

ブロックが有効になるのは、すべての `include*` のスイッチを通るとき。休止の状態には `includeSuspended`、freight_only のフラグには `includeFreight`、siding のフラグには `includeSidings`、種別 `tram` には `includeTram`、isolated のフラグには `includeIsolated` が要る。

有効な 2 つのブロックの間のリンクは、同じ車両がその先へ走れるときに通れる。

- `powerMode`：`any` は電化を問わない。`current` は共通の電流（キーの最初の部分の `dc`・`ac`・`none`・`unknown`）が要る。`system` は共通のキーが要る。キーを 2 つ持つブロックは、どちらかを持つブロックと繋がるので、2 つの方式の間を繋げる。
- `splitLinear`：両方のブロックに linear_motor のフラグがあるか、どちらにも無い。

通れるリンクを、Web Worker の中で union-find で繋ぐ。

- `per`：節点は（ブロック、軌間のキー）の組。リンクは、gauges(A) ∩ gauges(B) の各 g について (A, g) と (B, g) を繋ぐ。三線軌条のブロックは、繋がらない 2 つの節点になるので、2 つの網に属する。
- `dual`：節点はブロック。リンクは、gauges(A) ∩ gauges(B) が空でなければ A と B を繋ぐので、三線軌条のブロックが網と網を繋ぐ。

どの軌間のモードでも同じ絞り込みを当てはめる。結果として各ブロックに主の網の ID が付き、`per` モードの三線軌条のブロックには従の網の ID も付く。各網は総延長と、代表の名前（名前のある線のうちいちばん長いものの名前）を持つ。

### 境目

境目は、線路は繋がっているのに、軌間・電化・駆動が変わるためにルールが切る、有効な 2 つのブロックの間のリンクである。理由は次のとおりで、1 つのリンクに複数当てはまることもある。

- 軌間：`per` モードでは 2 つのブロックの軌間のキーが違う（ある軌間の車両がそこで止まる）。`dual` モードでは共通のキーが無い。
- 電化：上の `powerMode` の絞り込みを通らない。
- 駆動：上の `splitLinear` の絞り込みを通らない。

ブロックが無効なだけでルールが切るリンクは、境目ではない。パイプラインは、軌間のキー・電化のキー・linear_motor のフラグが違うブロックの間のリンクのすべての接点に点を置く（タイルの `boundary` レイヤー）。Web アプリは、今のルールが切るリンクの点を、理由とともに出す。

### 青函の例

パイプラインと Web アプリの両方がこの場合を試す（[`tests/fixtures/mini.osm`](../tests/fixtures/mini.osm) の way 101 から 132）。フィクスチャには、1435 mm の新幹線のブロック、本州と北海道の 1067 mm の在来線のブロック、三線軌条（`1067;1435`）のブロック 1 つがある。1067 mm の側を貨物だけが使うことは、別の 1067 mm の freight_only のブロックとして表す。

| ルール | 網 |
| --- | --- |
| `per`、貨物を含める | 2（新幹線、在来線） |
| `per`、貨物を除く | 3（新幹線。在来線は本州と北海道に分かれる） |
| `dual` | 1 |

## 公開するファイル

`<build_id>` はパイプラインの 1 回のビルドを表す。OSM のタイムスタンプと、`graph.bin`・`build_id` を除いた `graph.meta.json`・セグメントの GeoJSON・境目の GeoJSON の SHA-256 の先頭 8 桁の 16 進数からなる。たとえば `20261208T120000Z-cb7dd6e9`。同じ入力を同じコードで作り直すと同じ ID になる。パスはすべてデプロイする `dist/` の下。

### `latest.json`

```json
{ "build_id": "...", "osm_timestamp": "..." }
```

Web アプリは、今のビルドを知るために最初にこれを読む。

### `graph/<build_id>/graph.meta.json`

```json
{
  "version": 3,
  "build_id": "...",
  "osm_timestamp": "2026-12-09T00:00:00Z",
  "gauges": ["1067", "..."],
  "powers": ["dc:1500:contact_line", "..."],
  "kinds": ["rail", "..."],
  "names": ["東北本線", "..."],
  "nblocks": 0,
  "nlinks": 0
}
```

`osm_timestamp` は、入力の抽出ファイルのレプリケーションのタイムスタンプ（ISO 8601）。

### `graph/<build_id>/graph.bin`

リトルエンディアン。配列はすき間なく、次の順に続く。

| フィールド | 型 | 個数 | 意味 |
| --- | --- | --- | --- |
| magic | 4 バイト | 1 | ASCII の `SNRG` |
| version | u32 | 1 | `3` |
| nblocks | u32 | 1 | ブロックの数 |
| nlinks | u32 | 1 | リンクの数 |
| gauges | u32 | nblocks | ビット i が立つ = `meta.gauges[i]` |
| powers | u32 | nblocks | ビット i が立つ = `meta.powers[i]` |
| name | u32 | nblocks | `meta.names` の添字。`0xFFFFFFFF` = 名前なし |
| length_m | f32 | nblocks | ブロックの長さ（メートル） |
| bbox | f32 | nblocks × 4 | ブロックの線路の西・南・東・北の端（度）。読み込んだタイルに出ていない網にもアプリがズームできるようにする |
| kind | u8 | nblocks | `meta.kinds` の添字 |
| status | u8 | nblocks | `0` 営業中、`1` 休止 |
| flags | u8 | nblocks | フラグのビットマスク |
| padding | u8 | 0 から 3 | 4 の倍数までの 0 のバイト |
| links | u32 | nlinks × 2 | ブロックの番号の組 |

ブロックの番号は 0 から nblocks − 1 まで。

パイプラインの読み取りは [`pipeline/src/railnet_pipeline/graphbin.py`](../pipeline/src/railnet_pipeline/graphbin.py) の `decode_graph`。[`tests/fixtures/expected-graph/`](../tests/fixtures/expected-graph/) には、`tests/fixtures/mini.osm` と `tests/fixtures/overrides.yaml` から作った `graph.meta.json` と `graph.bin` がある。フィクスチャのビルドがこのバイト列をそのまま作らなくなると、パイプラインのテストが失敗する（作り直すには `mise run //pipeline:fixture`）。Web アプリの読み取りもこれで確かめる。

### `tiles/<build_id>/{z}/{x}/{y}.pbf`

tippecanoe が作る、圧縮していない Mapbox Vector Tiles で、ズーム 12 まで。ベクトルレイヤー `track` には、ブロック・way の名前・保安装置の組ごとに 1 つの地物がある。その名前と保安装置を持つブロックのセグメントを、ちょうど 2 つが出会う所で端と端を繋いだもの（`LineString`、1 本の線にならないときは `MultiLineString`）。タイルは地物をタイルの端で分ける。各地物は次の属性を持つ。

| 属性 | 型 | 意味 |
| --- | --- | --- |
| `block` | integer | ブロックの番号。MapLibre の `promoteId` に使う |
| `kind` | string | 種別の名前（`rail` など） |
| `status` | integer | `graph.bin` と同じ |
| `flags` | integer | `graph.bin` と同じ |
| `multi_gauge` | integer | ブロックに軌間のキーが 2 つ以上あれば `1`、なければ `0`。三線軌条を重ねて描くレイヤーがこれで絞り込む |
| `name` | string | [名前](#名前) に書いた way の名前。way に名前が無ければ無い |
| `protection` | string | way の `railway:atc`・`railway:ats`・`railway:atacs` から取った保安装置で、表示にだけ使う。`;` 区切りの項目で、`yes` は `atc`、方式名のあるものは `atc:DS`、`no` は何も出さない。way に無ければ無い |

ベクトルレイヤー `boundary` には、[境目](#境目) の候補ごとに 1 つの `Point` がある。軌間のキー・電化のキー・linear_motor のフラグが違う 2 つのブロックが出会う node で、リンクと node の組ごとに 1 つの点。属性は `link` の 1 つだけで、`graph.bin` でのリンクの番号（このレイヤーの MapLibre の `promoteId`）。tippecanoe は `--drop-rate=1` で動かすので、低いズームでも点は落ちない（落とすのは点だけで、`track` の線には効かない）。

Web アプリは、地物の状態（feature state）で地物を網ごとに塗り、境目を出す。このディレクトリには tippecanoe の `metadata.json` もある。

tippecanoe は `--maximum-tile-bytes=2097152`（2 MiB、圧縮前。Workers は転送のときにタイルを圧縮する）と `--coalesce-densest-as-needed` で動かす。ズーム 12 未満では、それでも大きすぎるタイルは一部の地物を隣にまとめる。どの線の形も残るが、隣の地物の属性で表示される。ズーム 12 では地物を落としたりまとめたりしてはならない。tippecanoe がズーム 12 のタイルを縮めたと報告すると tiles の手順は失敗し、何も公開しない。
