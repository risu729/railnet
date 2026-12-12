import { expect, test } from "bun:test";
import { encodeGraph } from "../src/graph/encode.ts";
import { parseGraph } from "../src/graph/format.ts";
import { AppliedStates, networkColors, type BlockState } from "../src/map/feature-state.ts";
import { DISABLED_COLOR, TRANSPARENT } from "../src/map/palette.ts";
import { computeNetworks } from "../src/networks/compute.ts";
import { DEFAULT_RULES, type Rules } from "../src/networks/rules.ts";
import { SEIKAN_BLOCK as S, seikan } from "./seikan.ts";

const { meta, bin } = encodeGraph(seikan);
const graph = parseGraph(meta, bin);
const compute = (rules: Partial<Rules> = {}) =>
  computeNetworks(graph, { ...DEFAULT_RULES, ...rules });

const changes = (
  applied: AppliedStates,
  result: ReturnType<typeof compute>,
  selected: number | null,
): Map<number, BlockState> => new Map(applied.changes(result, networkColors(result), selected));

test("the first result sets every block; only the multi-gauge block gets color2", () => {
  const applied = new AppliedStates(graph.gauges);
  const result = compute();
  const set = changes(applied, result, null);
  expect([...set.keys()]).toEqual([0, 1, 2, 3, 4, 5]);
  for (const [block, state] of set) {
    expect(Object.keys(state).toSorted()).toEqual(
      block === S.dualGauge ? ["color", "color2"] : ["color"],
    );
  }
  const colors = networkColors(result);
  expect(set.get(S.dualGauge)?.color2).toBe(colors[result.secondary[S.dualGauge]!]);
});

test("the same result and selection again sets nothing", () => {
  const applied = new AppliedStates(graph.gauges);
  const result = compute();
  changes(applied, result, 0);
  expect(changes(applied, compute(), 0).size).toBe(0);
});

test("a selection sets only `sel`, and only on the blocks entering or leaving it", () => {
  const applied = new AppliedStates(graph.gauges);
  const result = compute();
  changes(applied, result, null);
  const shinkansen = result.primary[S.shinkansenHonshu]!;
  const conventional = result.primary[S.conventionalHonshu]!;
  const dualSel = result.primary[S.dualGauge] === shinkansen ? 1 : 2;

  const select = changes(applied, result, shinkansen);
  expect(Object.fromEntries(select)).toEqual({
    [S.shinkansenHonshu]: { sel: 1 },
    [S.shinkansenHokkaido]: { sel: 1 },
    [S.dualGauge]: { sel: dualSel },
  });

  const move = changes(applied, result, conventional);
  expect(Object.fromEntries(move)).toEqual({
    [S.shinkansenHonshu]: { sel: 0 },
    [S.shinkansenHokkaido]: { sel: 0 },
    [S.dualGauge]: { sel: 3 - dualSel },
    [S.conventionalHonshu]: { sel: 1 },
    [S.freight]: { sel: 1 },
    [S.conventionalHokkaido]: { sel: 1 },
  });

  const clear = changes(applied, result, null);
  expect([...clear.values()].every((state) => Object.keys(state).join() === "sel")).toBe(true);
  expect(clear.size).toBe(4);
});

test("a rule change sets only the keys that changed", () => {
  const applied = new AppliedStates(graph.gauges);
  changes(applied, compute(), null);
  // Without freight track the freight block is disabled, and the conventional network
  // splits; the dual-gauge block's second colour may change, its first does not.
  const result = compute({ includeFreight: false });
  const set = changes(applied, result, null);
  expect(set.get(S.freight)).toEqual({ color: DISABLED_COLOR });
  expect(set.has(S.shinkansenHonshu)).toBe(false);
  for (const state of set.values()) expect("sel" in state).toBe(false);
  // In "dual" mode the dual-gauge block has no second network.
  const dual = changes(applied, compute({ gaugeMode: "dual" }), null);
  expect(dual.get(S.dualGauge)?.color2).toBe(TRANSPARENT);
});

test("stopping early leaves the rest for the next call", () => {
  const applied = new AppliedStates(graph.gauges);
  const result = compute();
  const colors = networkColors(result);
  const iterator = applied.changes(result, colors, null);
  iterator.next();
  iterator.next();
  iterator.return(undefined);
  expect([...applied.changes(result, colors, null)].map(([block]) => block)).toEqual([2, 3, 4, 5]);
});

test("hiding disabled track makes only the disabled blocks transparent", () => {
  const applied = new AppliedStates(graph.gauges);
  const result = compute({ includeFreight: false });
  const colors = networkColors(result);
  changes(applied, result, null);
  expect(applied.hidden(S.freight)).toBe(false);

  const hide = new Map(applied.changes(result, colors, null, false));
  expect(Object.fromEntries(hide)).toEqual({ [S.freight]: { color: TRANSPARENT } });
  expect(applied.hidden(S.freight)).toBe(true);
  expect(applied.hidden(S.shinkansenHonshu)).toBe(false);

  const show = new Map(applied.changes(result, colors, null, true));
  expect(Object.fromEntries(show)).toEqual({ [S.freight]: { color: DISABLED_COLOR } });
  expect(applied.hidden(S.freight)).toBe(false);
});
