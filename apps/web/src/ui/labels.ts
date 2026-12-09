// Japanese labels shown in the UI.

import {
  FLAG_FREIGHT_ONLY,
  FLAG_ISOLATED,
  FLAG_SIDING,
  FLAG_TOW_ONLY,
  type GraphMeta,
} from "../graph/format.ts";
import type { GaugeMode, IncludeRule } from "../networks/rules.ts";

export const GAUGE_MODE_LABEL: Record<GaugeMode, string> = {
  per: "軌間ごとに分ける",
  dual: "三線軌条で重なる網は繋ぐ",
  any: "軌間を問わず繋がっていれば1つ",
};

export const INCLUDE_LABEL: Record<IncludeRule, string> = {
  includeSuspended: "休止区間",
  includeFreight: "貨物専用線",
  includeSidings: "側線・車両基地・専用線",
  includeTowOnly: "牽引でしか通れない所",
  includeTram: "路面電車",
  includeIsolated: "展示・孤立した線路",
};

const KIND_LABEL: Record<string, string> = {
  rail: "普通鉄道",
  narrow_gauge: "特殊狭軌",
  subway: "地下鉄",
  light_rail: "ライトレール",
  tram: "路面電車",
  monorail: "モノレール",
};

const GAUGE_LABEL: Record<string, string> = {
  monorail: "モノレール",
  agt: "新交通（ゴムタイヤ）",
  unknown: "軌間不明",
};

export const kindLabel = (kind: string | undefined): string =>
  kind === undefined ? "不明" : (KIND_LABEL[kind] ?? kind);

export const gaugeLabel = (gauge: string): string =>
  GAUGE_LABEL[gauge] ?? (/^\d+$/.test(gauge) ? `${gauge} mm` : gauge);

/** Labels of the gauges in a bitmask over `meta.gauges`. */
export function gaugeLabels(meta: GraphMeta, mask: number): string[] {
  return meta.gauges.filter((_, bit) => ((mask >>> bit) & 1) === 1).map(gaugeLabel);
}

export function flagLabels(flags: number): string[] {
  const labels: string[] = [];
  if (flags & FLAG_FREIGHT_ONLY) labels.push("貨物専用");
  if (flags & FLAG_SIDING) labels.push("側線・車両基地・専用線");
  if (flags & FLAG_TOW_ONLY) labels.push("牽引でのみ通行");
  if (flags & FLAG_ISOLATED) labels.push("展示・孤立した線路");
  return labels;
}

const kmFormat = new Intl.NumberFormat("ja-JP", {
  maximumFractionDigits: 1,
  minimumFractionDigits: 1,
});
export const formatKm = (metres: number): string => `${kmFormat.format(metres / 1000)} km`;

const timeFormat = new Intl.DateTimeFormat("ja-JP", {
  timeZone: "Asia/Tokyo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

/** An ISO timestamp in Japan time, or the input unchanged when it does not parse. */
export function formatTimestamp(iso: string): string {
  const time = Date.parse(iso);
  return Number.isNaN(time) ? iso : `${timeFormat.format(time)}（日本時間）`;
}
