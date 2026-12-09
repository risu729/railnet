"""Split ways into segments, infer gauges, and build blocks and links.

The model is specified in docs/connectivity.md: segments meet only at real joins
(shared nodes that are not `railway=railway_crossing` or a `force_split` override),
blocks are maximal connected sets of segments with one attribute tuple, and links are
pairs of blocks that meet at a join.
"""

import struct
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import combinations, pairwise

from .extract import RawData, RawWay, Station
from .geo import UnionFind, angle_between, bearing, distance_m, line_length_m
from .model import (
    FLAG_TOW_ONLY,
    GAUGE_UNKNOWN,
    KINDS,
    LINE_ROUTE,
    MAX_GAUGES,
    NO_NAME,
    SERVICE_ROUTES,
    Attributes,
    Graph,
    gauge_sort_key,
)
from .overrides import Overrides
from .tags import classify_way, flags_from_tags, gauges_from_tags, kind_for_override

# Ways that end at a diamond crossing are paired with the arm that continues them
# most straight; arms bent by more than this are left unconnected.
STRAIGHT_TOLERANCE_DEG = 30.0
NEAR_MISS_M = 5.0
_GRID_DEG = 0.0001  # about 11 m north-south


@dataclass
class Segment:
    way: int
    coords: list[tuple[float, float]]
    start: int  # canonical node IDs of the two ends
    end: int
    length: float
    attrs: Attributes
    gauge_source: str  # "tag", "override", "inferred" or "unknown"
    name: str | None
    names: frozenset[str]
    name_tiers: tuple[tuple[str, ...], ...]
    block: int = -1


@dataclass
class NearMiss:
    node: int  # the dangling way end
    other: int  # the nearby track node that it does not share
    distance: float
    ways: tuple[int, int]


@dataclass
class BuildResult:
    graph: Graph
    segments: list[Segment]
    stations: list[Station]
    osm_timestamp: str
    near_misses: list[NearMiss] = field(default_factory=list)
    untagged_shared_nodes: list[int] = field(default_factory=list)
    missing_locations: int = 0


@dataclass
class _Way:
    raw: RawWay
    nodes: list[int]  # canonical node IDs
    kind: str
    status: int
    flags: int
    gauges: frozenset[str] | None
    gauge_source: str
    name_tiers: tuple[tuple[str, ...], ...]


class _NodeAliases:
    """Canonical node IDs after `force_join` overrides."""

    def __init__(self, joins: Iterable[tuple[int, int]]) -> None:
        self.parent: dict[int, int] = {}
        for a, b in joins:
            ra, rb = self(a), self(b)
            if ra != rb:
                self.parent[max(ra, rb)] = min(ra, rb)

    def __call__(self, node: int) -> int:
        while node in self.parent:
            node = self.parent[node]
        return node


def _prepare_ways(raw: RawData, overrides: Overrides, alias: _NodeAliases) -> list[_Way]:
    ways: list[_Way] = []
    for way_id in sorted(raw.ways):
        way = raw.ways[way_id]
        override = overrides.ways.get(way_id)
        classified = classify_way(way.tags)
        if classified is None:
            if override is None or override.status is None:
                continue
            kind, status = kind_for_override(way.tags), override.status
        else:
            kind, status = classified.kind, classified.status
            if override is not None and override.status is not None:
                status = override.status
        gauges = gauges_from_tags(way.tags, kind)
        gauge_source = "tag" if gauges else "missing"
        if override is not None and override.gauges is not None:
            gauges, gauge_source = override.gauges, "override"
        routes = raw.routes.get(way_id, [])
        passenger = any(route in SERVICE_ROUTES for route, _ in routes)
        flags = flags_from_tags(way.tags, passenger)
        if override is not None and override.tow_only is not None:
            flags = flags | FLAG_TOW_ONLY if override.tow_only else flags & ~FLAG_TOW_ONLY
        tiers = (
            tuple(sorted({name for route, name in routes if route == LINE_ROUTE})),
            tuple(sorted({name for route, name in routes if route in SERVICE_ROUTES})),
            (way.tags["name"],) if way.tags.get("name") else (),
        )
        ways.append(_Way(way, [alias(n) for n in way.nodes], kind, status, flags, gauges, gauge_source, tiers))
    return ways


def _end_bearing(segment: Segment, end: int) -> float:
    if end == 0:
        return bearing(segment.coords[0], segment.coords[1])
    return bearing(segment.coords[-1], segment.coords[-2])


def _pair_straight(
    ends: list[tuple[int, int]], through: list[tuple[tuple[int, int], tuple[int, int]]], segments: list[Segment]
) -> list[list[int]]:
    """Connection groups at a crossing: each way continues only straight through."""
    groups = [[a[0], b[0]] for a, b in through]
    used = {end for pair in through for end in pair}
    singles = [end for end in ends if end not in used]
    candidates = []
    for a, b in combinations(singles, 2):
        deviation = 180.0 - angle_between(_end_bearing(segments[a[0]], a[1]), _end_bearing(segments[b[0]], b[1]))
        if deviation <= STRAIGHT_TOLERANCE_DEG:
            candidates.append((deviation, a, b))
    for _, a, b in sorted(candidates):
        if a not in used and b not in used:
            used.update((a, b))
            groups.append([a[0], b[0]])
    return groups


def _infer_gauges(
    segments: list[Segment], gauges: list[frozenset[str] | None], groups: list[list[int]]
) -> list[tuple[frozenset[str], str]]:
    """Fill missing gauges from connected neighbours when the answer is unambiguous.

    Connected runs of segments without a gauge take the gauge set their known
    neighbours share when all neighbours have the same set; otherwise the single
    gauge common to all neighbours; otherwise "unknown".
    """
    runs = UnionFind(len(segments))
    for group in groups:
        missing = [s for s in group if gauges[s] is None]
        for other in missing[1:]:
            runs.union(missing[0], other)
    neighbours: dict[int, set[frozenset[str]]] = defaultdict(set)
    for group in groups:
        known = {gauges[s] for s in group if gauges[s] is not None}
        if not known:
            continue
        for s in group:
            if gauges[s] is None:
                neighbours[runs.find(s)].update(g for g in known if g is not None)
    result: list[tuple[frozenset[str], str]] = []
    for index, value in enumerate(gauges):
        if value is not None:
            result.append((value, segments[index].gauge_source))
            continue
        options = neighbours.get(runs.find(index), set())
        common = frozenset.intersection(*options) if options else frozenset()
        if len(options) == 1:
            result.append((next(iter(options)), "inferred"))
        elif len(common) == 1:
            result.append((common, "inferred"))
        else:
            result.append((frozenset({GAUGE_UNKNOWN}), "unknown"))
    return result


def _block_name(members: list[int], segments: list[Segment]) -> str | None:
    """The name covering the most length, preferring line relations, then services,
    then way names."""
    for tier in range(3):
        lengths: dict[str, float] = defaultdict(float)
        for s in members:
            for name in segments[s].name_tiers[tier]:
                lengths[name] += segments[s].length
        if lengths:
            return min(lengths, key=lambda name: (-lengths[name], name))
    return None


def _near_misses(ways: list[_Way], occurrences: dict[int, list[tuple[int, int]]]) -> list[NearMiss]:
    """Dangling way ends within NEAR_MISS_M of another track node they do not share."""
    grid: dict[tuple[int, int], list[tuple[int, int, tuple[float, float]]]] = defaultdict(list)
    for index, way in enumerate(ways):
        for node, point in zip(way.nodes, way.raw.coords, strict=True):
            grid[(int(point[0] // _GRID_DEG), int(point[1] // _GRID_DEG))].append((node, index, point))
    found: dict[tuple[int, int], NearMiss] = {}
    for index, way in enumerate(ways):
        for position in (0, len(way.nodes) - 1):
            node = way.nodes[position]
            if len(occurrences[node]) != 1:
                continue
            point = way.raw.coords[position]
            cx, cy = int(point[0] // _GRID_DEG), int(point[1] // _GRID_DEG)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for other, other_way, other_point in grid.get((cx + dx, cy + dy), ()):
                        if other == node or other_way == index:
                            continue
                        distance = distance_m(point, other_point)
                        key = (min(node, other), max(node, other))
                        if distance <= NEAR_MISS_M and (key not in found or found[key].distance > distance):
                            found[key] = NearMiss(node, other, distance, (way.raw.id, ways[other_way].raw.id))
    return [found[key] for key in sorted(found)]


def build_graph(raw: RawData, overrides: Overrides) -> BuildResult:
    alias = _NodeAliases(overrides.joins)
    ways = _prepare_ways(raw, overrides, alias)
    crossings = {alias(n) for n in raw.crossings}
    splits = {alias(n) for n in overrides.splits}

    occurrences: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for index, way in enumerate(ways):
        # A closed way lists its first node twice, so that node is a join of the loop.
        for position, node in enumerate(way.nodes):
            occurrences[node].append((index, position))
    special = {node for node, occ in occurrences.items() if len(occ) >= 2}
    # Nodes where two ways pass through each other without railway=railway_crossing:
    # either a slip or a crossing that lacks its tag. Reported, still joined.
    untagged_shared = [
        node
        for node in sorted(special - crossings - splits)
        if sum(1 for w, p in occurrences[node] if 0 < p < len(ways[w].nodes) - 1) >= 2
    ]

    segments: list[Segment] = []
    seg_gauges: list[frozenset[str] | None] = []
    ends_at: dict[int, list[tuple[int, int]]] = defaultdict(list)
    through_at: dict[int, list[tuple[tuple[int, int], tuple[int, int]]]] = defaultdict(list)
    for way in ways:
        last = len(way.nodes) - 1
        cuts = [0, *(i for i in range(1, last) if way.nodes[i] in special), last]
        first_segment = len(segments)
        for a, b in pairwise(cuts):
            coords = way.raw.coords[a : b + 1]
            names = frozenset(name for tier in way.name_tiers for name in tier)
            display = next((tier[0] for tier in way.name_tiers if tier), None)
            segment = Segment(
                way=way.raw.id,
                coords=coords,
                start=way.nodes[a],
                end=way.nodes[b],
                length=line_length_m(coords),
                attrs=Attributes(frozenset(), way.kind, way.status, way.flags),
                gauge_source=way.gauge_source,
                name=display,
                names=names,
                name_tiers=way.name_tiers,
            )
            index = len(segments)
            segments.append(segment)
            seg_gauges.append(way.gauges)
            if segment.start in special:
                ends_at[segment.start].append((index, 0))
            if segment.end in special:
                ends_at[segment.end].append((index, 1))
            if a > 0:
                through_at[way.nodes[a]].append(((index - 1, 1), (index, 0)))
        if way.nodes[0] == way.nodes[last] and way.nodes[0] in special:
            through_at[way.nodes[0]].append(((len(segments) - 1, 1), (first_segment, 0)))

    groups: list[list[int]] = []
    for node in sorted(ends_at):
        ends = ends_at[node]
        if node in crossings or node in splits:
            groups.extend(g for g in _pair_straight(ends, through_at[node], segments) if len(g) > 1)
        elif len(ends) > 1:
            groups.append(sorted({s for s, _ in ends}))

    for segment, (gauges, source) in zip(segments, _infer_gauges(segments, seg_gauges, groups), strict=True):
        segment.attrs = Attributes(gauges, segment.attrs.kind, segment.attrs.status, segment.attrs.flags)
        segment.gauge_source = source

    gauge_keys = sorted({g for s in segments for g in s.attrs.gauges}, key=gauge_sort_key)
    if len(gauge_keys) > MAX_GAUGES:
        raise ValueError(f"{len(gauge_keys)} gauge keys exceed the u32 bitmask: {gauge_keys}")
    gauge_bit = {g: 1 << i for i, g in enumerate(gauge_keys)}

    blocks = UnionFind(len(segments))
    for group in groups:
        by_attrs: dict[Attributes, list[int]] = defaultdict(list)
        for s in group:
            by_attrs[segments[s].attrs].append(s)
        for members in by_attrs.values():
            for other in members[1:]:
                blocks.union(members[0], other)
    block_index: dict[int, int] = {}
    members: list[list[int]] = []
    for s, segment in enumerate(segments):
        root = blocks.find(s)
        if root not in block_index:
            block_index[root] = len(members)
            members.append([])
        segment.block = block_index[root]
        members[segment.block].append(s)

    links: set[tuple[int, int]] = set()
    for group in groups:
        touching = sorted({segments[s].block for s in group})
        links.update(combinations(touching, 2))

    block_names = [_block_name(m, segments) for m in members]
    names = sorted({n for n in block_names if n is not None})
    name_index = {n: i for i, n in enumerate(names)}
    graph = Graph(gauges=gauge_keys, kinds=list(KINDS), names=names)
    for block, member_list in enumerate(members):
        attrs = segments[member_list[0]].attrs
        graph.block_gauges.append(sum(gauge_bit[g] for g in attrs.gauges))
        name = block_names[block]
        graph.block_name.append(NO_NAME if name is None else name_index[name])
        # Stored as f32 in graph.bin; keep the same value in memory so the report and
        # the validation see what the web app sees.
        length = sum(segments[s].length for s in member_list)
        graph.block_length.append(struct.unpack("<f", struct.pack("<f", length))[0])
        graph.block_kind.append(KINDS.index(attrs.kind))
        graph.block_status.append(attrs.status)
        graph.block_flags.append(attrs.flags)
    graph.links = sorted(links)

    return BuildResult(
        graph=graph,
        segments=segments,
        stations=raw.stations,
        osm_timestamp=raw.osm_timestamp,
        near_misses=_near_misses(ways, occurrences),
        untagged_shared_nodes=untagged_shared,
        missing_locations=raw.missing_locations,
    )
