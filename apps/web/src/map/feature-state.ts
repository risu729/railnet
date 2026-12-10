// The feature state of every block (src/map/layers.ts), and the changes that move the
// map from what it shows to a new result and selection. Kept apart from MapLibre so
// that the tests can check which keys are set.

import { popcount32, type NetworkResult } from "../networks/compute.ts";
import { DISABLED_COLOR, TRANSPARENT, networkColor } from "./palette.ts";

/** The keys of one block that changed; MapLibre merges them into its state. */
export interface BlockState {
  color?: string;
  color2?: string;
  sel?: number;
}

/** Colour per network. */
export const networkColors = (result: NetworkResult): string[] =>
  Array.from({ length: result.count }, (_, net) => networkColor(result, net));

export class AppliedStates {
  private readonly color: (string | undefined)[] = [];
  private readonly color2: (string | undefined)[] = [];
  private readonly sel: Uint8Array;
  /** 1 for blocks with more than one gauge key: the only ones given `color2`. */
  private readonly multiGauge: Uint8Array;

  constructor(gauges: Uint32Array) {
    this.sel = new Uint8Array(gauges.length);
    this.multiGauge = new Uint8Array(gauges.length);
    for (let b = 0; b < gauges.length; b++) {
      this.multiGauge[b] = popcount32(gauges[b]!) > 1 ? 1 : 0;
    }
  }

  /**
   * Yields each block whose state differs from what was applied, with only the keys
   * that changed, and records them as applied. Stopping early leaves the remaining
   * blocks as they were, so a later call still finds them.
   */
  *changes(
    result: NetworkResult,
    colors: readonly string[],
    selected: number | null,
    showDisabled = true,
  ): Generator<[block: number, state: BlockState]> {
    const target = selected ?? -1;
    const disabled = showDisabled ? DISABLED_COLOR : TRANSPARENT;
    for (let block = 0; block < this.sel.length; block++) {
      const net = result.primary[block]!;
      const net2 = result.secondary[block]!;
      const color = net >= 0 ? colors[net]! : disabled;
      const color2 =
        this.multiGauge[block] === 1 ? (net2 >= 0 ? colors[net2]! : TRANSPARENT) : undefined;
      const sel = net >= 0 && net === target ? 1 : net2 >= 0 && net2 === target ? 2 : 0;
      if (this.color[block] === color && this.color2[block] === color2 && this.sel[block] === sel) {
        continue;
      }
      const state: BlockState = {};
      if (this.color[block] !== color) state.color = this.color[block] = color;
      if (color2 !== undefined && this.color2[block] !== color2) {
        state.color2 = this.color2[block] = color2;
      }
      if (this.sel[block] !== sel) state.sel = this.sel[block] = sel;
      yield [block, state];
    }
  }

  /** Whether the block was last given no visible colour: disabled while those are hidden. */
  hidden(block: number): boolean {
    const color2 = this.color2[block];
    return this.color[block] === TRANSPARENT && (color2 === undefined || color2 === TRANSPARENT);
  }
}
