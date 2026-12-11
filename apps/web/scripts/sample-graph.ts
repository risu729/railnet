// A small hand-made graph around the Seikan Tunnel, with approximate real coordinates,
// for local development before the pipeline has produced real data. It is synthetic:
// lines, coordinates and lengths are simplified and must not be read as OSM data.

import type { BlockInput, GraphInput } from "../src/graph/encode.ts";
import {
  FLAG_FREIGHT_ONLY,
  FLAG_LINEAR_MOTOR,
  FLAG_SIDING,
  STATUS_SUSPENDED,
} from "../src/graph/format.ts";

type Coordinates = [number, number][];

interface SampleBlock extends Omit<BlockInput, "lengthM"> {
  line: Coordinates;
  /** The tiles' `protection` property; only on the sample, not in the graph. */
  protection?: string;
}

// Stations and junctions, [longitude, latitude].
const P = {
  hachinohe: [141.431, 40.509],
  shinAomori: [140.694, 40.827],
  aomori: [140.734, 40.829],
  kanita: [140.636, 41.041],
  nakaoguni: [140.598, 41.068],
  shinNakaoguni: [140.565, 41.085],
  okutsugaruImabetsu: [140.515, 41.145],
  minmaya: [140.432, 41.188],
  kikonai: [140.434, 41.678],
  shinHakodateHokuto: [140.648, 41.905],
  goryokaku: [140.737, 41.8],
  hakodate: [140.726, 41.773],
  hirosaki: [140.485, 40.598],
} satisfies Record<string, [number, number]>;

export const SAMPLE_BLOCKS: SampleBlock[] = [
  {
    name: "東北新幹線",
    gauges: ["1435"],
    kind: "rail",
    protection: "atc:DS",
    line: [P.hachinohe, [141.2, 40.62], [140.95, 40.76], P.shinAomori],
  },
  {
    name: "北海道新幹線",
    gauges: ["1435"],
    kind: "rail",
    line: [P.shinAomori, [140.62, 40.93], [140.585, 41.05], P.shinNakaoguni],
  },
  {
    // The dual-gauge section through the Seikan Tunnel.
    name: "海峡線",
    gauges: ["1067", "1435"],
    kind: "rail",
    line: [
      P.shinNakaoguni,
      P.okutsugaruImabetsu,
      [140.47, 41.22],
      [140.4, 41.35],
      [140.36, 41.5],
      P.kikonai,
    ],
  },
  {
    name: "北海道新幹線",
    gauges: ["1435"],
    kind: "rail",
    line: [P.kikonai, [140.53, 41.8], P.shinHakodateHokuto],
  },
  {
    // Freight trains only since 2016.
    name: "海峡線",
    gauges: ["1067"],
    kind: "rail",
    flags: FLAG_FREIGHT_ONLY,
    line: [P.nakaoguni, P.shinNakaoguni],
  },
  {
    name: "津軽線",
    gauges: ["1067"],
    kind: "rail",
    line: [P.aomori, [140.7, 40.88], P.kanita, P.nakaoguni],
  },
  {
    name: "津軽線",
    gauges: ["1067"],
    kind: "rail",
    status: STATUS_SUSPENDED,
    powers: ["none"],
    line: [P.nakaoguni, [140.53, 41.12], P.minmaya],
  },
  {
    name: "青い森鉄道線",
    gauges: ["1067"],
    kind: "rail",
    line: [P.hachinohe, [141.38, 40.69], [141.128, 40.866], [140.86, 40.9], P.aomori],
  },
  {
    name: "奥羽本線",
    gauges: ["1067"],
    kind: "rail",
    line: [P.aomori, P.shinAomori, [140.58, 40.7], P.hirosaki],
  },
  {
    name: "道南いさりび鉄道線",
    gauges: ["1067"],
    kind: "rail",
    line: [P.kikonai, [140.55, 41.74], [140.64, 41.79], P.goryokaku],
  },
  {
    name: "函館本線",
    gauges: ["1067"],
    kind: "rail",
    line: [P.hakodate, P.goryokaku, P.shinHakodateHokuto, [140.67, 42.0]],
  },
  {
    name: "函館運輸所",
    gauges: ["1067"],
    kind: "rail",
    flags: FLAG_SIDING,
    line: [P.goryokaku, [140.745, 41.806], [140.752, 41.81]],
  },
  {
    name: "函館市電",
    gauges: ["1372"],
    kind: "tram",
    line: [
      [140.705, 41.771],
      [140.716, 41.765],
      [140.727, 41.773],
      [140.751, 41.788],
      [140.792, 41.783],
    ],
  },
];

/** Block index pairs that share a real join node. */
export const SAMPLE_LINKS: [number, number][] = [
  [0, 1],
  [1, 2],
  [2, 3],
  [4, 2],
  [5, 4],
  [5, 6],
  [7, 5],
  [7, 8],
  [2, 9],
  [9, 10],
  [10, 11],
];

const EARTH_RADIUS_M = 6_371_008.8;
const radians = (degrees: number) => (degrees * Math.PI) / 180;

function lineBbox(line: Coordinates): [number, number, number, number] {
  const lngs = line.map(([lng]) => lng);
  const lats = line.map(([, lat]) => lat);
  return [Math.min(...lngs), Math.min(...lats), Math.max(...lngs), Math.max(...lats)];
}

function lineLength(line: Coordinates): number {
  let total = 0;
  for (let i = 1; i < line.length; i++) {
    const [lng1, lat1] = line[i - 1]!;
    const [lng2, lat2] = line[i]!;
    const a =
      Math.sin(radians(lat2 - lat1) / 2) ** 2 +
      Math.cos(radians(lat1)) * Math.cos(radians(lat2)) * Math.sin(radians(lng2 - lng1) / 2) ** 2;
    total += 2 * EARTH_RADIUS_M * Math.asin(Math.sqrt(a));
  }
  return total;
}

// Simplified electrification: Shinkansen 25 kV AC, conventional lines 20 kV AC, the
// tram 600 V DC; a block that sets `powers` keeps it.
const SAMPLE_POWERS = [
  "dc:600:contact_line",
  "ac:20000:50:contact_line",
  "ac:25000:50:contact_line",
  "none",
];
const samplePowers = (block: SampleBlock): readonly string[] =>
  block.powers ??
  (block.kind === "tram"
    ? ["dc:600:contact_line"]
    : block.gauges.includes("1435")
      ? ["ac:25000:50:contact_line"]
      : ["ac:20000:50:contact_line"]);

export const sampleGraph = (): GraphInput => ({
  buildId: "sample",
  osmTimestamp: "2026-12-09T00:00:00Z",
  gauges: ["1067", "1435", "1372"],
  powers: SAMPLE_POWERS,
  kinds: ["rail", "tram"],
  blocks: SAMPLE_BLOCKS.map(({ line, protection: _protection, ...block }) => ({
    ...block,
    powers: samplePowers({ line, ...block }),
    lengthM: lineLength(line),
    bbox: lineBbox(line),
  })),
  links: SAMPLE_LINKS,
});

/** The tracks as GeoJSON with the same properties as the vector tiles. */
export function sampleGeoJson() {
  return {
    type: "FeatureCollection",
    features: SAMPLE_BLOCKS.map((block, index) => ({
      type: "Feature",
      properties: {
        block: index,
        kind: block.kind,
        status: block.status ?? 0,
        flags: block.flags ?? 0,
        multi_gauge: block.gauges.length > 1 ? 1 : 0,
        name: block.name ?? null,
        ...(block.protection === undefined ? {} : { protection: block.protection }),
      },
      geometry: { type: "LineString", coordinates: block.line },
    })),
  };
}

/** What a car needs to run on a block: its gauges, electrification and linear motor drive. */
const vehicle = (block: SampleBlock): string =>
  JSON.stringify([
    [...block.gauges].toSorted(),
    [...samplePowers(block)].toSorted(),
    ((block.flags ?? 0) & FLAG_LINEAR_MOTOR) !== 0,
  ]);

const same = (p: [number, number], q: [number, number]): boolean => p[0] === q[0] && p[1] === q[1];

/**
 * The boundary points with the same properties as the tiles' boundary layer: one at
 * the shared end of each link whose blocks differ in gauge, electrification or drive.
 */
export function sampleBoundaries() {
  const features = SAMPLE_LINKS.flatMap(([a, b], link) => {
    const first = SAMPLE_BLOCKS[a]!;
    const second = SAMPLE_BLOCKS[b]!;
    if (vehicle(first) === vehicle(second)) return [];
    const ends = [first.line[0]!, first.line.at(-1)!];
    const joint = ends.find((end) => second.line.some((point) => same(point, end)));
    if (joint === undefined) return [];
    return [
      {
        type: "Feature",
        properties: { link },
        geometry: { type: "Point", coordinates: joint },
      },
    ];
  });
  return { type: "FeatureCollection", features };
}
