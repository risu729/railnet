import type { LoadedBuild } from "../graph/load.ts";
import { formatTimestamp } from "./labels.ts";

interface Props {
  build: LoadedBuild;
  elapsedMs: number | undefined;
  basemapAvailable: boolean;
}

export function BuildInfo({ build, elapsedMs, basemapAvailable }: Props) {
  const { graph, latest, source } = build;
  return (
    <section className="build-info" aria-labelledby="build-heading">
      <h2 id="build-heading">データ</h2>
      <dl>
        <dt>OSM の時点</dt>
        <dd>{formatTimestamp(latest.osm_timestamp)}</dd>
        <dt>ビルド</dt>
        <dd>
          <code>{latest.build_id}</code>
        </dd>
        <dt>区間・接続</dt>
        <dd>
          {graph.nblocks.toLocaleString("ja-JP")} 区間・{graph.nlinks.toLocaleString("ja-JP")} 接続
        </dd>
        {elapsedMs !== undefined && (
          <>
            <dt>計算時間</dt>
            <dd>{elapsedMs.toFixed(1)} ms</dd>
          </>
        )}
      </dl>
      {source.kind === "sample" && (
        <p className="notice">
          開発用のサンプルデータ（青函トンネル周辺を手で作った例）を表示しています。
        </p>
      )}
      {!basemapAvailable && (
        <p className="notice">背景地図を読み込めなかったため、線路だけを表示しています。</p>
      )}
      <p className="license">
        地図データ ©{" "}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">
          OpenStreetMap contributors
        </a>
        （ODbL）
      </p>
    </section>
  );
}
