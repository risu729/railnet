import { Bug, Code, Database, ExternalLink, Info } from "lucide-react";
import type { LoadedBuild } from "../graph/load.ts";
import { formatTimestamp } from "./labels.ts";

const REPOSITORY = "https://github.com/risu729/railnet";

interface Props {
  build: LoadedBuild;
  elapsedMs: number | undefined;
  basemapAvailable: boolean;
}

/** What the map shows, the build it was made from, links and the licence. */
export function BuildInfo({ build, elapsedMs, basemapAvailable }: Props) {
  const { graph, latest, source } = build;
  return (
    <div className="about">
      <section className="group" aria-labelledby="about-heading">
        <h3 id="about-heading" className="group-title">
          <Info aria-hidden="true" />
          この地図について
        </h3>
        <p className="prose">
          物理的に繋がっている線路を1つの「網」として色分けします。何を繋がりとみなすかは「分け方」で選べ、網はブラウザの中で計算します。線路の形は
          OpenStreetMap から取っています。
        </p>
        {source.kind === "sample" && (
          <p className="notice">
            開発用のサンプルデータ（青函トンネル周辺を手で作った例）を表示しています。
          </p>
        )}
        {!basemapAvailable && (
          <p className="notice">背景地図を読み込めなかったため、線路だけを表示しています。</p>
        )}
      </section>
      <section className="group" aria-labelledby="build-heading">
        <h3 id="build-heading" className="group-title">
          <Database aria-hidden="true" />
          データ
        </h3>
        <dl className="details">
          <dt>OSM の時点</dt>
          <dd>{formatTimestamp(latest.osm_timestamp)}</dd>
          <dt>ビルド</dt>
          <dd>
            <code>{latest.build_id}</code>
          </dd>
          <dt>区間・接続</dt>
          <dd>
            {graph.nblocks.toLocaleString("ja-JP")} 区間・{graph.nlinks.toLocaleString("ja-JP")}{" "}
            接続
          </dd>
          {elapsedMs !== undefined && (
            <>
              <dt>計算時間</dt>
              <dd>{elapsedMs.toFixed(1)} ms</dd>
            </>
          )}
        </dl>
      </section>
      <ul className="links">
        <li>
          <a href={REPOSITORY} target="_blank" rel="noopener">
            <Code aria-hidden="true" />
            ソースコード（GitHub）
            <ExternalLink className="external" aria-hidden="true" />
          </a>
        </li>
        <li>
          <a href={`${REPOSITORY}/issues/new/choose`} target="_blank" rel="noopener">
            <Bug aria-hidden="true" />
            不具合・データの誤りを報告
            <ExternalLink className="external" aria-hidden="true" />
          </a>
        </li>
      </ul>
      <p className="license">
        地図データ ©{" "}
        <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">
          OpenStreetMap contributors
        </a>
        （ODbL）
      </p>
    </div>
  );
}
