"""Reference implementation of the viewer's connectivity rules (docs/connectivity.md#rules).

The web app computes the same thing in a Web Worker; this implementation backs the
pipeline's tests, the expected-connectivity validation and the build report.
"""

from collections import defaultdict
from dataclasses import dataclass, field, fields
from typing import Literal

from .geo import UnionFind
from .model import (
    FLAG_FREIGHT_ONLY,
    FLAG_ISOLATED,
    FLAG_SIDING,
    FLAG_TOW_ONLY,
    KINDS,
    NO_NAME,
    STATUS_SUSPENDED,
    Graph,
)

GaugeMode = Literal["per", "dual", "any"]
TRAM = KINDS.index("tram")


@dataclass(frozen=True)
class Rules:
    gaugeMode: GaugeMode = "per"  # names as in docs/connectivity.md
    includeSuspended: bool = False
    includeFreight: bool = True
    includeSidings: bool = True
    includeTowOnly: bool = True
    includeTram: bool = True
    includeIsolated: bool = False

    @classmethod
    def from_mapping(cls, values: dict | None) -> Rules:
        values = values or {}
        known = {f.name for f in fields(cls)}
        unknown = set(values) - known
        if unknown:
            raise ValueError(f"unknown rules {sorted(unknown)}")
        if values.get("gaugeMode", "per") not in ("per", "dual", "any"):
            raise ValueError(f"gaugeMode must be per, dual or any, got {values['gaugeMode']!r}")
        for name, value in values.items():
            if name != "gaugeMode" and not isinstance(value, bool):
                raise ValueError(f"{name} must be true or false")
        return cls(**values)


@dataclass
class Network:
    id: int
    length: float
    name: int  # index into graph.names, or NO_NAME
    blocks: list[int] = field(default_factory=list)


@dataclass
class Result:
    primary: list[int]  # network per block, -1 when the block is disabled
    secondary: list[int]  # second network of a multi-gauge block in "per" mode, else -1
    networks: list[Network]
    # Per block: (gauge bit, network) for each gauge of an enabled block
    by_gauge: list[list[tuple[int, int]]]

    def networks_of(self, block: int, gauge_bits: int | None = None) -> set[int]:
        """Networks a block belongs to, optionally only through the given gauge bits."""
        return {net for bit, net in self.by_gauge[block] if gauge_bits is None or gauge_bits >> bit & 1}


def enabled(graph: Graph, block: int, rules: Rules) -> bool:
    flags = graph.block_flags[block]
    return not (
        (graph.block_status[block] == STATUS_SUSPENDED and not rules.includeSuspended)
        or (flags & FLAG_FREIGHT_ONLY and not rules.includeFreight)
        or (flags & FLAG_SIDING and not rules.includeSidings)
        or (flags & FLAG_TOW_ONLY and not rules.includeTowOnly)
        or (graph.block_kind[block] == TRAM and not rules.includeTram)
        or (flags & FLAG_ISOLATED and not rules.includeIsolated)
    )


def _bits(mask: int) -> list[int]:
    return [i for i in range(32) if mask >> i & 1]


def compute_networks(graph: Graph, rules: Rules | None = None) -> Result:
    rules = rules or Rules()
    n = graph.nblocks
    on = [enabled(graph, b, rules) for b in range(n)]
    per = rules.gaugeMode == "per"
    # Union-find nodes: (block, gauge bit) in "per" mode, blocks otherwise.
    node_of: dict[tuple[int, int], int] = {}
    uf = UnionFind()
    for b in range(n):
        if not on[b]:
            continue
        if per:
            for bit in _bits(graph.block_gauges[b]):
                node_of[(b, bit)] = uf.add()
        else:
            node_of[(b, -1)] = uf.add()
    for a, b in graph.links:
        if not (on[a] and on[b]):
            continue
        common = graph.block_gauges[a] & graph.block_gauges[b]
        if per:
            for bit in _bits(common):
                uf.union(node_of[(a, bit)], node_of[(b, bit)])
        elif rules.gaugeMode == "any" or common:
            uf.union(node_of[(a, -1)], node_of[(b, -1)])

    network_of_root: dict[int, int] = {}
    networks: list[Network] = []
    primary = [-1] * n
    secondary = [-1] * n
    by_gauge: list[list[tuple[int, int]]] = [[] for _ in range(n)]
    for b in range(n):
        if not on[b]:
            continue
        found: list[int] = []
        for bit in _bits(graph.block_gauges[b]):
            root = uf.find(node_of[(b, bit if per else -1)])
            if root not in network_of_root:
                network_of_root[root] = len(networks)
                networks.append(Network(len(networks), 0.0, NO_NAME))
            net = network_of_root[root]
            by_gauge[b].append((bit, net))
            if net not in found:
                found.append(net)
        if not found:  # a block without gauges cannot occur, but stay total
            continue
        primary[b] = found[0]
        if len(found) > 1:
            secondary[b] = found[1]
        for net in found:
            networks[net].blocks.append(b)
            networks[net].length += graph.block_length[b]

    for network in networks:
        lengths: dict[int, float] = defaultdict(float)
        for b in network.blocks:
            if graph.block_name[b] != NO_NAME:
                lengths[graph.block_name[b]] += graph.block_length[b]
        if lengths:
            network.name = min(lengths, key=lambda i: (-lengths[i], i))
    return Result(primary, secondary, networks, by_gauge)
