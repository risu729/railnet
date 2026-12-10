import { expect, test } from "bun:test";
import { DEFAULT_DISPLAY, isDefaultDisplay, normalizeDisplay } from "../src/ui/display.ts";

test("defaults draw everything as before", () => {
  expect(DEFAULT_DISPLAY).toEqual({
    showBoundaries: true,
    showDisabled: true,
    lineWidth: 1,
    dimmedOpacity: 0.2,
  });
  expect(isDefaultDisplay(normalizeDisplay(null))).toBe(true);
});

test("stored values are kept when valid and replaced by defaults otherwise", () => {
  expect(
    normalizeDisplay({
      showBoundaries: false,
      showDisabled: false,
      lineWidth: 2,
      dimmedOpacity: 0,
    }),
  ).toEqual({ showBoundaries: false, showDisabled: false, lineWidth: 2, dimmedOpacity: 0 });
  expect(
    normalizeDisplay({ showBoundaries: "no", lineWidth: 10, dimmedOpacity: Number.NaN }),
  ).toEqual(DEFAULT_DISPLAY);
  expect(normalizeDisplay({ lineWidth: "2" }).lineWidth).toBe(1);
});
