// Japanese labels shown in the UI.

import {
  FLAG_FREIGHT_ONLY,
  FLAG_ISOLATED,
  FLAG_LINEAR_MOTOR,
  FLAG_SIDING,
  type GraphMeta,
} from "../graph/format.ts";
import type { CutReason } from "../networks/boundaries.ts";
import type { GaugeMode, IncludeRule, PowerMode } from "../networks/rules.ts";

export const GAUGE_MODE_LABEL: Record<GaugeMode, string> = {
  per: "軌間ごとに分ける",
  dual: "三線軌条で重なる網は繋ぐ",
};

export const INCLUDE_LABEL: Record<IncludeRule, string> = {
  includeSuspended: "休止区間",
  includeFreight: "貨物専用線",
  includeSidings: "側線・車両基地・専用線",
  includeTram: "路面電車",
  includeIsolated: "展示・孤立した線路",
};

export const POWER_MODE_LABEL: Record<PowerMode, string> = {
  any: "問わない",
  current: "直流・交流・非電化で分ける",
  system: "電圧・周波数・集電方式まで分ける",
};

export const POWER_MODE_HINT =
  "電車が同じ電気のまま走れる線路だけをつなぐ（気動車なら電化を問わない）。電化が分からない線路は切り離す";

export const SPLIT_LINEAR_LABEL = "リニアモーターの線を分ける";
export const SPLIT_LINEAR_HINT =
  "大江戸線などリニアモーターで走る車両は、普通の線路を自分で走れない";

const SUPPLY_LABEL: Record<string, string> = {
  contact_line: "架線",
  rail: "第三軌条",
  "4th_rail": "第四軌条",
  "ground-level_power_supply": "地表集電",
};

const formatVolts = (volts: number): string =>
  volts >= 1000 && volts % 1000 === 0 ? `${volts / 1000} kV` : `${volts} V`;

/** An electrification key (`meta.powers`) in Japanese, such as 直流 1500 V・架線. */
export function powerLabel(key: string): string {
  if (key === "none") return "非電化";
  if (key === "unknown") return "電化不明";
  const parts = key.split(":");
  const supply = (value: string | undefined): string =>
    value === undefined ? "" : `・${SUPPLY_LABEL[value] ?? value}`;
  if (parts[0] === "dc" && parts.length === 3) {
    return `直流 ${formatVolts(Number(parts[1]))}${supply(parts[2])}`;
  }
  if (parts[0] === "ac" && parts.length === 4) {
    return `交流 ${formatVolts(Number(parts[1]))} ${parts[2]} Hz${supply(parts[3])}`;
  }
  return key;
}

/** Labels of the electrification keys in a bitmask over `meta.powers`. */
export function powerLabels(meta: GraphMeta, mask: number): string[] {
  return meta.powers.filter((_, bit) => ((mask >>> bit) & 1) === 1).map(powerLabel);
}

const KIND_LABEL: Record<string, string> = {
  rail: "普通鉄道",
  narrow_gauge: "特殊狭軌",
  subway: "地下鉄",
  light_rail: "ライトレール",
  tram: "路面電車",
  monorail: "モノレール",
  funicular: "ケーブルカー",
};

const GAUGE_LABEL: Record<string, string> = {
  monorail: "モノレール",
  agt: "新交通（ゴムタイヤ）",
  funicular: "ケーブルカー",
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
  if (flags & FLAG_LINEAR_MOTOR) labels.push("リニアモーター");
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

export const BOUNDARIES_LABEL = "車両が先へ行けない境目（▲）";
export const BOUNDARIES_HINT =
  "線路は繋がっていても、今のルールで網が切れる所に出す。拡大すると出て、押すと理由が分かる";
export const BOUNDARY_TITLE = "同じ車両はこの先へ行けない";

export const SHOW_DISABLED_LABEL = "どの網にも入らない線路（灰色）";
export const SHOW_DISABLED_HINT = "分け方で外した線路。消しても網は変わらない";
export const LINE_WIDTH_LABEL = "線の太さ";
export const DIMMED_OPACITY_LABEL = "網を選んだときのほかの線の濃さ";
export const DIMMED_OPACITY_HINT = "0% にすると、選んだ網だけが見える";

/** Why a boundary stops a car, in Japanese, such as 軌間が違う（1067 mm と 1435 mm）. */
export function cutReasonLabel(meta: GraphMeta, reason: CutReason): string {
  if (reason.kind === "linear") return "リニアモーターの線と普通の線の境目";
  const gauge = reason.kind === "gauge";
  const side = (mask: number): string =>
    (gauge ? gaugeLabels(meta, mask) : powerLabels(meta, mask)).join("・") || "なし";
  return `${gauge ? "軌間" : "電化"}が違う（${side(reason.a)} と ${side(reason.b)}）`;
}

const PROTECTION_LABEL: Record<string, string> = { atc: "ATC", ats: "ATS", atacs: "ATACS" };

/**
 * The `protection` tile property (`;`-separated items such as `atc:DS` or `ats`, from
 * the OSM tags railway:atc, railway:ats and railway:atacs) in display form, such as
 * ATC（DS）.
 */
export function protectionLabels(protection: string): string[] {
  return protection.split(";").map((item) => {
    const colon = item.indexOf(":");
    const key = colon < 0 ? item : item.slice(0, colon);
    const name = PROTECTION_LABEL[key] ?? key;
    return colon < 0 ? name : `${name}（${item.slice(colon + 1)}）`;
  });
}
