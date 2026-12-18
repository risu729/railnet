import { expect, test } from "bun:test";
import { PALETTE_OKLAB, PALETTE_SIZE, paletteColor } from "../src/map/palette.ts";

const linear = (v: number) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

/** OKLab of an sRGB hex colour (https://bottosson.github.io/posts/oklab/). */
function oklab(hex: string): [number, number, number] {
  const [r, g, b] = [1, 3, 5].map((i) =>
    linear(Number.parseInt(hex.slice(i, i + 2), 16) / 255),
  ) as [number, number, number];
  const l = Math.cbrt(0.412_221_470_8 * r + 0.536_332_536_3 * g + 0.051_445_992_9 * b);
  const m = Math.cbrt(0.211_903_498_2 * r + 0.680_699_545_1 * g + 0.107_396_956_6 * b);
  const s = Math.cbrt(0.088_302_461_9 * r + 0.281_718_837_6 * g + 0.629_978_700_5 * b);
  return [
    0.210_454_255_3 * l + 0.793_617_785 * m - 0.004_072_046_8 * s,
    1.977_998_495_1 * l - 2.428_592_205 * m + 0.450_593_709_9 * s,
    0.025_904_037_1 * l + 0.782_771_766_2 * m - 0.808_675_766 * s,
  ];
}

test("PALETTE_OKLAB holds the OKLab of every palette colour", () => {
  expect(PALETTE_OKLAB).toHaveLength(PALETTE_SIZE);
  for (let i = 0; i < PALETTE_SIZE; i++) {
    const expected = oklab(paletteColor(i));
    for (let k = 0; k < 3; k++) expect(PALETTE_OKLAB[i]![k]).toBeCloseTo(expected[k]!, 4);
  }
});
