"""Split ways into segments, infer gauges, and build blocks and links.

The model is specified in docs/connectivity.md: segments meet only at real joins
(shared nodes that are not `railway=railway_crossing`, a `force_split` override or a
node that ways on different levels pass through),
blocks are maximal connected sets of segments with one attribute tuple, and links are
pairs of blocks that meet at a join.
"""

import math
import struct
from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from itertools import combinations, pairwise

from .extract import RawData, RawWay, Station
from .geo import (
    UnionFind,
    angle_between,
    bearing,
    closest_on_segment,
    distance_m,
    line_length_m,
    point_in_ring,
    point_line_distance_m,
)
from .model import (
    FLAG_FREIGHT_ONLY,
    FLAG_ISOLATED,
    FLAG_LINEAR_MOTOR,
    GAUGE_AGT,
    GAUGE_FUNICULAR,
    GAUGE_MONORAIL,
    GAUGE_UNKNOWN,
    KINDS,
    LINE_ROUTE,
    MAX_GAUGES,
    MAX_POWERS,
    NO_NAME,
    POWER_NONE,
    POWER_UNKNOWN,
    SERVICE_ROUTES,
    STATUS_SUSPENDED,
    Attributes,
    Graph,
    gauge_sort_key,
    power_sort_key,
)
from .overrides import Overrides
from .tags import (
    MAIN_USAGES,
    OWN_USAGES,
    classify_way,
    flags_from_tags,
    gauges_from_tags,
    is_abolished,
    is_linear_motor,
    kind_for_override,
    powers_from_tags,
    train_protection,
    unreadable_gauge,
    unreadable_power,
)

# Ways that end at a diamond crossing are paired with the arm that continues them
# most straight; arms bent by more than this are left unconnected. The direction of an
# arm is measured this far along it from the crossing, so that a short first edge does
# not decide it.
STRAIGHT_TOLERANCE_DEG = 30.0
CROSSING_BEARING_M = 15.0
NEAR_MISS_M = 5.0
# A dangling way end this close to another track on the same level is joined to it:
# the centre lines of two tracks only come this close where one merges into the other,
# since parallel track centres are about 3 m apart or more even on tramways
# (docs/connectivity.md#自動で繋ぐ所).
SNAP_M = 2.0
# A snapped end that lands this close to a node of the other track joins that node
# instead of a new point on the edge.
SNAP_NODE_M = 0.5
# Way ends on a turntable or traverser, or this close to its outline, are joined.
TURNTABLE_M = 2.0
_END_CELL_DEG = 0.001  # about 110 m north-south
# Gauge keys of systems that are not steel wheel on steel rail. Gauges are never
# inferred across them.
NON_STEEL = frozenset({GAUGE_MONORAIL, GAUGE_AGT, GAUGE_FUNICULAR})
_STATUS_NAMES = ("active", "suspended")
# A network of one gauge shorter than this, where that gauge's rail ends but track of
# another gauge goes on, is checked like a join with no common gauge: it is the kind of
# piece that one way tagged with too few gauges cuts off (docs/data.md#軌間の切れ目).
SHORT_GAUGE_NETWORK_KM = 20.0


@dataclass
class Segment:
    way: int
    coords: list[tuple[float, float]]
    start: int  # canonical node IDs of the two ends
    end: int
    length: float
    attrs: Attributes
    gauge_source: str  # "tag", "override", "inferred" or "unknown"
    power_source: str  # "tag", "inferred" or "unknown"
    name: str | None
    names: frozenset[str]
    protection: tuple[
        str, ...
    ] = ()  # tags.train_protection of the way, for display only
    block: int = -1


@dataclass
class NearMiss:
    node: int  # the dangling way end
    way: int  # the way that ends there
    other_way: int  # the track that passes within NEAR_MISS_M without sharing a node
    distance: float


@dataclass(frozen=True, order=True)
class Boundary:
    link: int  # index into graph.links
    lon: float
    lat: float


def _vehicle_attrs(attrs: Attributes) -> tuple[frozenset[str], frozenset[str], bool]:
    """The attributes that decide whether a car can run on: gauge, electrification, drive."""
    return attrs.gauges, attrs.powers, bool(attrs.flags & FLAG_LINEAR_MOTOR)


@dataclass
class AutoJoin:
    node: int  # the way end that was joined
    way: int  # the way that ends there
    other_way: (
        int  # the track it was joined to; for a turntable, another way ending on it
    )
    distance: float
    reason: str  # "near" or "turntable"


@dataclass
class IsolatedPiece:
    """A connected piece of track flagged isolated (docs/connectivity.md#孤立した線路)."""

    name: str | None
    km: float
    way: int  # the longest way, to find the piece on a map
    point: tuple[float, float]


@dataclass(frozen=True)
class GaugeBreak:
    """A join of two ways that share no gauge, where no third way that shares a gauge
    with both joins too, or an end of a short network of one gauge where track of
    another gauge goes on (docs/data.md#軌間の切れ目)."""

    node: int
    point: tuple[float, float]
    ways: tuple[
        tuple[int, tuple[str, ...]], ...
    ]  # (way, gauge keys) of every way joined there
    # The short networks that end here, as (gauge, length in km); empty for a join with
    # no common gauge only.
    short_networks: tuple[tuple[str, float], ...] = ()


@dataclass
class AbolishedLine:
    """Disused track with an `end_date` that the build leaves out, by name and date
    (docs/connectivity.md#含める-osm-の-way)."""

    name: str | None
    end_date: str
    km: float
    ways: int
    way: int  # the longest way, to find it on a map
    point: tuple[float, float]


def _abolished(raw: RawData, overrides: Overrides) -> list[AbolishedLine]:
    groups: dict[tuple[str, str], list[tuple[float, int, tuple[float, float]]]] = (
        defaultdict(list)
    )
    for way_id, way in raw.ways.items():
        if way_id in overrides.ways or not is_abolished(
            way.tags, raw.osm_timestamp[:10]
        ):
            continue
        key = (way.tags.get("name", ""), way.tags["end_date"].strip())
        groups[key].append(
            (line_length_m(way.coords), way_id, way.coords[len(way.coords) // 2])
        )
    lines = []
    for (name, end_date), items in groups.items():
        _, longest, point = max(items)
        km = sum(item[0] for item in items) / 1000
        lines.append(
            AbolishedLine(name or None, end_date, km, len(items), longest, point)
        )
    return sorted(lines, key=lambda line: (-line.km, line.way))


@dataclass
class OddGauge:
    way: int
    value: str  # the raw `gauge` tag, or the gauge key that did not fit the bitmask
    km: float
    reason: str  # "unreadable" or "folded"


@dataclass
class OddPower:
    way: int
    value: str  # the raw electrification tags, or the key that did not fit the bitmask
    km: float
    reason: str  # "unreadable" or "folded"


@dataclass
class BuildResult:
    graph: Graph
    segments: list[Segment]
    stations: list[Station]
    osm_timestamp: str
    near_misses: list[NearMiss] = field(default_factory=list)
    auto_joins: list[AutoJoin] = field(default_factory=list)
    isolated: list[IsolatedPiece] = field(default_factory=list)
    untagged_shared_nodes: list[int] = field(default_factory=list)
    # Shared nodes where ways on different levels pass through, treated as crossings
    grade_separated_nodes: list[int] = field(default_factory=list)
    # (crossing node, way) for each way ending at a crossing without a straight partner
    unpaired_crossing_ends: list[tuple[int, int]] = field(default_factory=list)
    odd_gauges: list[OddGauge] = field(default_factory=list)
    odd_powers: list[OddPower] = field(default_factory=list)
    abolished: list[AbolishedLine] = field(default_factory=list)
    # Where linked blocks differ in what decides whether a car can run on: gauge,
    # electrification or drive. The web app shows those that the rules cut.
    boundaries: list[Boundary] = field(default_factory=list)
    gauge_breaks: list[GaugeBreak] = field(default_factory=list)
    override_problems: list[str] = field(default_factory=list)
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
    powers: frozenset[str] | None
    # True for linear-motor track, False for a way in a passenger route relation that
    # is not, None when it is inferred from the neighbours.
    linear: bool | None
    name: str | None  # the name to show (docs/connectivity.md#名前)
    # Every relation name (not its route_master's) and the way's name or label, which
    # the expected checks match lines against.
    names: frozenset[str]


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


def _prepare_ways(
    raw: RawData, overrides: Overrides, alias: _NodeAliases, problems: list[str]
) -> tuple[list[_Way], dict[int, str], dict[int, str]]:
    """The included ways with their attributes, and the raw gauge and electrification
    values that could not be read. Way and name overrides that match no included way,
    or change nothing, are added to `problems`."""
    ways: list[_Way] = []
    unreadable: dict[int, str] = {}
    unreadable_powers: dict[int, str] = {}
    # name entry -> whether a matched way lacks propulsion=linear_motor
    linear_names: dict[str, bool] = {}
    for way_id in sorted(set(overrides.ways) - set(raw.ways)):
        problems.append(f"way {way_id}: not in the extract")
    for way_id in sorted(raw.ways):
        way = raw.ways[way_id]
        override = overrides.ways.get(way_id)
        classified = classify_way(way.tags, raw.osm_timestamp[:10])
        if classified is None:
            if override is None:
                continue
            if override.status is None:
                problems.append(
                    f"way {way_id}: not included track; an override adds it only with `status`"
                )
                continue
            kind, status = kind_for_override(way.tags), override.status
        else:
            kind, status = classified.kind, classified.status
            if override is not None and override.status is not None:
                if override.status == status:
                    problems.append(
                        f"way {way_id}: status already {_STATUS_NAMES[status]} in OSM"
                    )
                status = override.status
        gauges = gauges_from_tags(way.tags, kind)
        gauge_source = "tag" if gauges else "missing"
        odd = unreadable_gauge(way.tags, kind)
        if odd is not None:
            unreadable[way_id] = odd
        if override is not None and override.gauges is not None:
            if override.gauges == gauges:
                problems.append(
                    f"way {way_id}: gauge already {';'.join(sorted(gauges))} in OSM"
                )
            gauges, gauge_source = override.gauges, "override"
        routes = raw.routes.get(way_id, [])
        passenger = any(route in SERVICE_ROUTES for route, _, _ in routes)
        flags = flags_from_tags(way.tags, passenger)
        if override is not None and override.freight_only is not None:
            value = override.freight_only
            if bool(flags & FLAG_FREIGHT_ONLY) == value:
                problems.append(
                    f"way {way_id}: freight_only is already {str(value).lower()} without the override"
                )
            flags = flags | FLAG_FREIGHT_ONLY if value else flags & ~FLAG_FREIGHT_ONLY
        powers = powers_from_tags(way.tags)
        odd_power = unreadable_power(way.tags)
        if odd_power is not None:
            unreadable_powers[way_id] = odd_power
        tagged_linear = is_linear_motor(way.tags)
        linear: bool | None = True if tagged_linear else (False if passenger else None)
        # A name entry matches the way's `name` or the name of a route relation it is in:
        # depot and crossover ways often carry the line only through the relation.
        for name in {
            way.tags.get("name"),
            *(name for _, name, _ in routes),
        } & overrides.linear_names.keys():
            linear_names[name] = linear_names.get(name, False) or not tagged_linear
            linear = True
        if override is not None and override.linear_motor is not None:
            # Compare with what the tags and name entries give; an inferred value is not
            # known yet, so an override of track in no passenger route always counts.
            if linear is not None and linear == override.linear_motor:
                problems.append(
                    f"way {way_id}: linear_motor is already {str(override.linear_motor).lower()} without the override"
                )
            linear = override.linear_motor
        # Names to show, in order (docs/connectivity.md#名前): line relations, then the
        # way's own name, then service relations, whose names often carry a direction
        # or a train type. Relations count by their route_master's name when they have one.
        own_name = (way.tags["name"],) if way.tags.get("name") else ()
        lines = tuple(
            sorted({shown for route, _, shown in routes if route == LINE_ROUTE})
        )
        if override is not None and override.label is not None:
            if own_name:
                problems.append(
                    f"way {way_id}: label is set but the way already has a name"
                )
            elif lines:
                problems.append(
                    f"way {way_id}: label is set but a route=railway relation names the way"
                )
            else:
                own_name = (override.label,)
        services = tuple(
            sorted({shown for route, _, shown in routes if route in SERVICE_ROUTES})
        )
        shown_name = next(
            (tier[0] for tier in (lines, own_name, services) if tier), None
        )
        names = frozenset({*(name for _, name, _ in routes), *own_name})
        ways.append(
            _Way(
                way,
                [alias(n) for n in way.nodes],
                kind,
                status,
                flags,
                gauges,
                gauge_source,
                powers,
                linear,
                shown_name,
                names,
            )
        )
    for name in sorted(overrides.linear_names):
        if name not in linear_names:
            problems.append(
                f"name {name}: no included way or its route relation has this name"
            )
        elif not linear_names[name]:
            problems.append(
                f"name {name}: every way it matches already has propulsion=linear_motor"
            )
    return ways, unreadable, unreadable_powers


def _end_bearing(segment: Segment, end: int) -> float:
    """Bearing from a segment end to the point CROSSING_BEARING_M along the segment."""
    coords = segment.coords if end == 0 else segment.coords[::-1]
    origin = coords[0]
    travelled = 0.0
    for a, b in pairwise(coords):
        step = distance_m(a, b)
        if step > 0 and travelled + step >= CROSSING_BEARING_M:
            t = (CROSSING_BEARING_M - travelled) / step
            return bearing(origin, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        travelled += step
    return bearing(origin, coords[-1])


End = tuple[int, int]  # (segment index, 0 for its start or 1 for its end)


def _pair_straight(
    ends: list[End], through: list[tuple[End, End]], segments: list[Segment]
) -> tuple[list[list[int]], list[End]]:
    """Connection groups at a diamond crossing: each way continues only straight through.

    Returns the groups and the ends of ways that end at the crossing without a partner.
    """
    groups = [[a[0], b[0]] for a, b in through]
    used = {end for pair in through for end in pair}
    singles = [end for end in ends if end not in used]
    candidates = []
    for a, b in combinations(singles, 2):
        deviation = 180.0 - angle_between(
            _end_bearing(segments[a[0]], a[1]), _end_bearing(segments[b[0]], b[1])
        )
        if deviation <= STRAIGHT_TOLERANCE_DEG:
            candidates.append((deviation, a, b))
    for _, a, b in sorted(candidates):
        if a not in used and b not in used:
            used.update((a, b))
            groups.append([a[0], b[0]])
    return groups, [end for end in singles if end not in used]


def _infer_from_neighbours(
    values: list[frozenset[str] | None],
    groups: list[list[int]],
    usable: Callable[[frozenset[str]], bool],
) -> list[frozenset[str] | None]:
    """Fill missing values from connected neighbours when the answer is unambiguous.

    Connected runs of segments without a value take the set their usable neighbours
    have when all of them have the same set; otherwise the single key common to all
    of them; otherwise None.
    """
    runs = UnionFind(len(values))
    for group in groups:
        missing = [s for s in group if values[s] is None]
        for other in missing[1:]:
            runs.union(missing[0], other)
    neighbours: dict[int, set[frozenset[str]]] = defaultdict(set)
    for group in groups:
        known = {v for s in group if (v := values[s]) is not None and usable(v)}
        if not known:
            continue
        for s in group:
            if values[s] is None:
                neighbours[runs.find(s)].update(known)
    result: list[frozenset[str] | None] = []
    for index, value in enumerate(values):
        if value is not None:
            result.append(value)
            continue
        options = neighbours.get(runs.find(index), set())
        common = frozenset.intersection(*options) if options else frozenset()
        if len(options) == 1:
            result.append(next(iter(options)))
        elif len(common) == 1:
            result.append(common)
        else:
            result.append(None)
    return result


def _infer_gauges(
    segments: list[Segment],
    gauges: list[frozenset[str] | None],
    groups: list[list[int]],
) -> list[tuple[frozenset[str], str]]:
    """Fill missing gauges from connected neighbours when the answer is unambiguous,
    else "unknown". Only steel-rail neighbours count: a monorail or rubber-tyred
    neighbour says nothing about a rail's gauge.
    """
    inferred = _infer_from_neighbours(
        gauges, groups, lambda g: not g & NON_STEEL and GAUGE_UNKNOWN not in g
    )
    result: list[tuple[frozenset[str], str]] = []
    for index, (value, found) in enumerate(zip(gauges, inferred, strict=True)):
        if value is not None:
            result.append((value, segments[index].gauge_source))
        elif found is not None:
            result.append((found, "inferred"))
        else:
            result.append((frozenset({GAUGE_UNKNOWN}), "unknown"))
    return result


def _infer_powers(
    powers: list[frozenset[str] | None], groups: list[list[int]]
) -> list[tuple[frozenset[str], str]]:
    """Electrification keys and their source; missing ones are inferred like gauges."""
    inferred = _infer_from_neighbours(powers, groups, lambda p: POWER_UNKNOWN not in p)
    return [
        (value, "tag")
        if value is not None
        else (
            (found, "inferred")
            if found is not None
            else (frozenset({POWER_UNKNOWN}), "unknown")
        )
        for value, found in zip(powers, inferred, strict=True)
    ]


_LINEAR = frozenset({"linear"})
_CONVENTIONAL = frozenset({"conventional"})


def _infer_linear(linear: list[bool | None], groups: list[list[int]]) -> list[bool]:
    """Track in no passenger route relation (depots, sidings, connectors) is linear
    when all its known neighbours are; everything else is not."""
    values = [None if v is None else (_LINEAR if v else _CONVENTIONAL) for v in linear]
    return [
        v == _LINEAR for v in _infer_from_neighbours(values, groups, lambda _: True)
    ]


def _fold_gauges(segments: list[Segment]) -> dict[str, float]:
    """Keep at most MAX_GAUGES gauge keys: the rarest numeric keys (by length) become
    "unknown". Returns the folded keys with their length in km."""
    length: dict[str, float] = defaultdict(float)
    for segment in segments:
        for g in segment.attrs.gauges:
            length[g] += segment.length / 1000
    if len(length) <= MAX_GAUGES:
        return {}
    numeric = [g for g in length if g not in NON_STEEL and g != GAUGE_UNKNOWN]
    budget = (
        MAX_GAUGES - len(set(length) & NON_STEEL) - 1
    )  # one bit stays for "unknown"
    keep = set(sorted(numeric, key=lambda g: (-length[g], gauge_sort_key(g)))[:budget])
    folded = {g: length[g] for g in numeric if g not in keep}
    for segment in segments:
        if segment.attrs.gauges & folded.keys():
            gauges = (segment.attrs.gauges - folded.keys()) | {GAUGE_UNKNOWN}
            segment.attrs = replace(segment.attrs, gauges=gauges)
            segment.gauge_source = "unknown"
    return folded


def _fold_powers(segments: list[Segment]) -> dict[str, float]:
    """Keep at most MAX_POWERS electrification keys: the rarest keys (by length) other
    than "none" become "unknown". Returns the folded keys with their length in km."""
    length: dict[str, float] = defaultdict(float)
    for segment in segments:
        for p in segment.attrs.powers:
            length[p] += segment.length / 1000
    if len(length) <= MAX_POWERS:
        return {}
    systems = [p for p in length if p not in (POWER_NONE, POWER_UNKNOWN)]
    budget = MAX_POWERS - (POWER_NONE in length) - 1  # one bit stays for "unknown"
    keep = set(sorted(systems, key=lambda p: (-length[p], power_sort_key(p)))[:budget])
    folded = {p: length[p] for p in systems if p not in keep}
    for segment in segments:
        if segment.attrs.powers & folded.keys():
            powers = (segment.attrs.powers - folded.keys()) | {POWER_UNKNOWN}
            segment.attrs = replace(segment.attrs, powers=powers)
            segment.power_source = "unknown"
    return folded


def _block_name(members: list[int], segments: list[Segment]) -> str | None:
    """The segment name covering the most length. Each segment has already chosen its
    own name, so a short named siding cannot name a block of other track."""
    lengths: dict[str, float] = defaultdict(float)
    for s in members:
        name = segments[s].name
        if name is not None:
            lengths[name] += segments[s].length
    return min(lengths, key=lambda name: (-lengths[name], name)) if lengths else None


def _cell(point: tuple[float, float]) -> tuple[int, int]:
    return (math.floor(point[0] / _END_CELL_DEG), math.floor(point[1] / _END_CELL_DEG))


def _near_misses(
    ways: list[_Way], occurrences: dict[int, list[tuple[int, int]]]
) -> list[NearMiss]:
    """Dangling way ends within NEAR_MISS_M of an edge of another track that they do not
    share a node with. Ways that already share a node with the dangling way are skipped.

    The dangling ends go into a grid; every edge then looks up the cells its bounding
    box covers. One entry is kept per pair of ways, the closest.
    """
    ends: list[tuple[int, int, tuple[float, float]]] = []  # (node, way index, point)
    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    for index, way in enumerate(ways):
        for position in sorted({0, len(way.nodes) - 1}):
            node = way.nodes[position]
            if len(occurrences[node]) == 1:
                cells[_cell(way.raw.coords[position])].append(len(ends))
                ends.append((node, index, way.raw.coords[position]))
    if not ends:
        return []
    touching: dict[int, set[int]] = {}
    for _, index, _ in ends:
        if index not in touching:
            touching[index] = {
                w for node in ways[index].nodes for w, _ in occurrences[node]
            }
    margin_lat = NEAR_MISS_M / 111_000
    margin_lon = margin_lat * 2  # generous at Japan's latitudes
    found: dict[tuple[int, int], NearMiss] = {}
    for other, way in enumerate(ways):
        for a, b in pairwise(way.raw.coords):
            x0, y0 = _cell((min(a[0], b[0]) - margin_lon, min(a[1], b[1]) - margin_lat))
            x1, y1 = _cell((max(a[0], b[0]) + margin_lon, max(a[1], b[1]) + margin_lat))
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    for end in cells.get((x, y), ()):
                        node, index, point = ends[end]
                        if other in touching[index]:
                            continue
                        distance = point_line_distance_m(point, [a, b])
                        if distance > NEAR_MISS_M:
                            continue
                        first, second = ways[index].raw.id, way.raw.id
                        key = (min(first, second), max(first, second))
                        current = found.get(key)
                        if current is None or (distance, node) < (
                            current.distance,
                            current.node,
                        ):
                            found[key] = NearMiss(node, first, second, distance)
    return sorted(found.values(), key=lambda m: (m.distance, m.node, m.other_way))


def _level(tags: Mapping[str, str]) -> tuple[str, bool, bool]:
    """Ways on different layers, or one on a bridge or in a tunnel and one not, never snap."""
    return (
        tags.get("layer", "0").strip(),
        tags.get("bridge", "no") != "no",
        tags.get("tunnel", "no") != "no",
    )


def _layer_number(tags: Mapping[str, str]) -> float | None:
    try:
        return float(tags.get("layer", "0"))
    except ValueError:
        return None


# Tunnels that are at ground level by definition.
_GROUND_TUNNELS = frozenset({"no", "building_passage", "avalanche_protector"})


def _other_level(a: Mapping[str, str], b: Mapping[str, str]) -> bool:
    """Two ways on different `layer` values of which one is on a bridge or in a tunnel
    and the other not. Two ways that are both in tunnels, or both on bridges, often
    differ in `layer` only in how they were tagged, such as the tracks of a subway
    junction."""
    layer_a, layer_b = _layer_number(a), _layer_number(b)
    if layer_a is None or layer_b is None or layer_a == layer_b:
        return False
    bridge_a, bridge_b = (tags.get("bridge", "no") != "no" for tags in (a, b))
    tunnel_a, tunnel_b = (
        tags.get("tunnel", "no") not in _GROUND_TUNNELS for tags in (a, b)
    )
    return bridge_a != bridge_b or tunnel_a != tunnel_b


def _grade_separated(
    ways: list[_Way], occurrences: dict[int, list[tuple[int, int]]], nodes: set[int]
) -> list[int]:
    """Shared nodes where every way passes through and two of them are on different
    levels: OSM draws one line over or under the other with a common node by mistake.
    Where a way ends at the node, the node is a switch or the end of a bridge or tunnel,
    and the levels of the ways only say how they were tagged, so it stays a join."""
    found = []
    for node in sorted(nodes):
        here = occurrences[node]
        if not all(0 < p < len(ways[w].nodes) - 1 for w, p in here):
            continue
        tags = [(ways[w].raw.tags, w) for w, _ in here]
        if any(w != other and _other_level(a, b) for a, w in tags for b, other in tags):
            found.append(node)
    return found


def _gauges_fit(a: frozenset[str] | None, b: frozenset[str] | None) -> bool:
    """Tagged gauges must share a gauge; a monorail or rubber-tyred way only snaps to its own
    kind of track."""
    if a is not None and b is not None:
        return bool(a & b)
    known = a if a is not None else b
    return known is None or not known & NON_STEEL


def _dangling_ends(
    ways: list[_Way], occurrences: dict[int, list[tuple[int, int]]], blocked: set[int]
) -> Iterable[tuple[int, int, tuple[float, float]]]:
    """(way index, position, point) of every way end that no other included way shares
    and that is not a crossing or force_split node."""
    for index, way in enumerate(ways):
        for position in sorted({0, len(way.nodes) - 1}):
            node = way.nodes[position]
            if len(occurrences[node]) == 1 and node not in blocked:
                yield index, position, way.raw.coords[position]


def _near_blocked(
    ways: list[_Way], blocked: set[int]
) -> dict[tuple[int, int], list[tuple[float, float]]]:
    """Points of the crossing and force_split nodes, by grid cell."""
    cells: dict[tuple[int, int], list[tuple[float, float]]] = defaultdict(list)
    for way in ways:
        for node, point in zip(way.nodes, way.raw.coords, strict=True):
            if node in blocked:
                cells[_cell(point)].append(point)
    return cells


def _close_to(
    cells: dict[tuple[int, int], list[tuple[float, float]]], point: tuple[float, float]
) -> bool:
    x, y = _cell(point)
    return any(
        distance_m(point, other) <= NEAR_MISS_M
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        for other in cells.get((x + dx, y + dy), ())
    )


def _turntable_joins(
    ways: list[_Way],
    turntables: list[list[tuple[float, float]]],
    occurrences: dict[int, list[tuple[int, int]]],
    blocked: set[int],
    log: list[AutoJoin],
) -> list[tuple[int, int]]:
    """Join the dangling way ends that lie on each turntable or traverser."""
    cells: dict[tuple[int, int], list[tuple[int, int, tuple[float, float]]]] = (
        defaultdict(list)
    )
    for end in _dangling_ends(ways, occurrences, blocked):
        cells[_cell(end[2])].append(end)
    margin_lat = TURNTABLE_M / 111_000
    margin_lon = margin_lat * 2
    joins: list[tuple[int, int]] = []
    for outline in turntables:
        closed = len(outline) >= 4 and outline[0] == outline[-1]
        x0, y0 = _cell(
            (
                min(p[0] for p in outline) - margin_lon,
                min(p[1] for p in outline) - margin_lat,
            )
        )
        x1, y1 = _cell(
            (
                max(p[0] for p in outline) + margin_lon,
                max(p[1] for p in outline) + margin_lat,
            )
        )
        found: list[
            tuple[int, int, float]
        ] = []  # (way index, position, distance to the outline)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for index, position, point in cells.get((x, y), ()):
                    inside = closed and point_in_ring(point, outline)
                    distance = 0.0 if inside else point_line_distance_m(point, outline)
                    if distance <= TURNTABLE_M:
                        found.append((index, position, distance))
        if len(found) < 2:
            continue
        found.sort(key=lambda e: (ways[e[0]].raw.id, e[1]))
        anchor_index, anchor_position, _ = found[0]
        anchor = ways[anchor_index].nodes[anchor_position]
        for index, position, distance in found[1:]:
            joins.append((anchor, ways[index].nodes[position]))
            raw_node = ways[index].raw.nodes[position]
            log.append(
                AutoJoin(
                    raw_node,
                    ways[index].raw.id,
                    ways[anchor_index].raw.id,
                    distance,
                    "turntable",
                )
            )
    return joins


def _snap_joins(
    ways: list[_Way],
    occurrences: dict[int, list[tuple[int, int]]],
    blocked: set[int],
    log: list[AutoJoin],
) -> list[tuple[int, int]]:
    """Join each dangling way end to the closest track within SNAP_M on the same level.

    When the closest point lies on an edge away from that edge's nodes, a new node is
    put into the other way there (a negative ID, never an OSM node). An end within
    NEAR_MISS_M of a crossing or force_split node is left alone: there, only the
    crossing and override rules decide what connects.
    """
    ends: list[
        tuple[int, int, tuple[float, float]]
    ] = []  # (way index, position, point)
    cells: dict[tuple[int, int], list[int]] = defaultdict(list)
    near_blocked = _near_blocked(ways, blocked)
    for index, position, point in _dangling_ends(ways, occurrences, blocked):
        if not _close_to(near_blocked, point):
            cells[_cell(point)].append(len(ends))
            ends.append((index, position, point))
    touching = {
        index: {w for node in ways[index].nodes for w, _ in occurrences[node]}
        for index in {e[0] for e in ends}
    }
    levels = [_level(way.raw.tags) for way in ways]
    margin_lat = SNAP_M / 111_000
    margin_lon = margin_lat * 2
    # end -> (distance, other way index, edge index, t, point)
    best: dict[int, tuple[float, int, int, float, tuple[float, float]]] = {}
    for other, way in enumerate(ways):
        for edge, (a, b) in enumerate(pairwise(way.raw.coords)):
            x0, y0 = _cell((min(a[0], b[0]) - margin_lon, min(a[1], b[1]) - margin_lat))
            x1, y1 = _cell((max(a[0], b[0]) + margin_lon, max(a[1], b[1]) + margin_lat))
            for x in range(x0, x1 + 1):
                for y in range(y0, y1 + 1):
                    for end in cells.get((x, y), ()):
                        index, _, point = ends[end]
                        if other in touching[index] or levels[other] != levels[index]:
                            continue
                        if not _gauges_fit(ways[index].gauges, way.gauges):
                            continue
                        distance, t, closest = closest_on_segment(point, a, b)
                        if distance > SNAP_M:
                            continue
                        candidate = (distance, other, edge, t, closest)
                        current = best.get(end)
                        if current is None or candidate[:4] < current[:4]:
                            best[end] = candidate
    joins: list[tuple[int, int]] = []
    inserts: dict[int, list[tuple[int, float, int, tuple[float, float]]]] = defaultdict(
        list
    )
    next_id = -1
    for end in sorted(best):
        index, position, _ = ends[end]
        node = ways[index].nodes[position]
        distance, other, edge, t, closest = best[end]
        way = ways[other]
        a, b = way.raw.coords[edge], way.raw.coords[edge + 1]
        if distance_m(closest, a) <= SNAP_NODE_M:
            target = way.nodes[edge]
        elif distance_m(closest, b) <= SNAP_NODE_M:
            target = way.nodes[edge + 1]
        else:
            target = next_id
            next_id -= 1
            inserts[other].append((edge, t, target, closest))
        joins.append((node, target))
        log.append(
            AutoJoin(
                ways[index].raw.nodes[position],
                ways[index].raw.id,
                way.raw.id,
                distance,
                "near",
            )
        )
    for other, items in inserts.items():
        way = ways[other]
        nodes, coords = list(way.raw.nodes), list(way.raw.coords)
        for edge, _, target, closest in sorted(items, reverse=True):
            nodes.insert(edge + 1, target)
            coords.insert(edge + 1, closest)
        way.raw = replace(way.raw, nodes=nodes, coords=coords)
    return joins


def _occurrences(ways: list[_Way]) -> dict[int, list[tuple[int, int]]]:
    found: dict[int, list[tuple[int, int]]] = defaultdict(list)
    for index, way in enumerate(ways):
        # A closed way lists its first node twice, so that node is a join of the loop.
        for position, node in enumerate(way.nodes):
            found[node].append((index, position))
    return found


def _realias(ways: list[_Way], joins: list[tuple[int, int]]) -> _NodeAliases:
    alias = _NodeAliases(joins)
    for way in ways:
        way.nodes = [alias(n) for n in way.raw.nodes]
    return alias


def _flag_isolated(
    ways: list[_Way],
    segments: list[Segment],
    groups: list[list[int]],
    route_relations: Mapping[int, set[int]],
    switch_groups: list[list[int]] | None = None,
) -> list[IsolatedPiece]:
    """Flag the track that is not part of a working line (docs/connectivity.md#孤立した線路).

    Pieces join segments that the default rules join: the same gauges and the same
    status. An active piece is part of a working line when, for a route relation it
    carries, it shares a gauge with the longest active piece of that relation and
    reaches it over active track of any gauge; or when it has a way that is not `service`
    track and has `usage=main` or `branch`, is a funicular, or is a named heritage or
    tourist railway, and is not, by the first test, a stray piece of a route relation it
    carries; or when it joins no other track at all, has a way
    with `usage=industrial`, `freight` or `military`, and has such a way that is not
    `service` track or is named, or has a switch (a private railway of its own); or when it
    has no route relation and the working active pieces it joins carry every gauge of it
    between them.
    A suspended piece is part of a working line when it joins one, sharing a gauge. Every
    other piece is isolated.
    """
    main_ways = {
        way.raw.id
        for way in ways
        if way.raw.tags.get("usage") in MAIN_USAGES and "service" not in way.raw.tags
    }
    # Running lines of their own that no route relation names: a funicular, and a named
    # heritage or tourist railway (`usage=tourism`, `railway:preserved=yes` or
    # `railway=preserved`) such as the SLスチーム号 at the 京都鉄道博物館. A museum's
    # unnamed display and yard track is not one.
    main_ways |= {
        way.raw.id
        for way in ways
        if "service" not in way.raw.tags
        and (
            way.kind == "funicular"
            or (
                way.raw.tags.get("name")
                and (
                    way.raw.tags.get("usage") == "tourism"
                    or way.raw.tags.get("railway:preserved") == "yes"
                    or way.raw.tags.get("railway") == "preserved"
                )
            )
        )
    }
    # Private and freight railways that join no other track are networks of their own
    # when they have running track (a way that is not `service` track, or a named one)
    # or a switch. Sidings, yards and spurs without a switch are a site's track cut off
    # from what it serves, such as a depot whose tracks meet only at an unmapped traverser.
    own_ways = {way.raw.id for way in ways if way.raw.tags.get("usage") in OWN_USAGES}
    running_ways = {
        way.raw.id
        for way in ways
        if "service" not in way.raw.tags or way.raw.tags.get("name")
    }
    pieces = UnionFind(len(segments))
    reach = UnionFind(len(segments))  # active track, whatever its gauge
    for group in groups:
        same: dict[tuple[frozenset[str], int], list[int]] = defaultdict(list)
        for s in group:
            same[(segments[s].attrs.gauges, segments[s].attrs.status)].append(s)
        for members in same.values():
            for other in members[1:]:
                pieces.union(members[0], other)
        active = [s for s in group if segments[s].attrs.status != STATUS_SUSPENDED]
        for other in active[1:]:
            reach.union(active[0], other)
    members: dict[int, list[int]] = defaultdict(list)
    for index in range(len(segments)):
        members[pieces.find(index)].append(index)
    first = {
        piece: segments[piece_members[0]] for piece, piece_members in members.items()
    }
    suspended = {
        piece
        for piece, segment in first.items()
        if segment.attrs.status == STATUS_SUSPENDED
    }
    relations: dict[int, dict[int, float]] = {}
    for piece, piece_members in members.items():
        lengths: dict[int, float] = defaultdict(float)
        for s in piece_members:
            for relation in route_relations.get(segments[s].way, ()):
                lengths[relation] += segments[s].length
        relations[piece] = lengths
    # The longest active piece of each route relation.
    anchor: dict[int, tuple[float, int]] = {}
    for piece, lengths in relations.items():
        if piece in suspended:
            continue
        for relation, length in lengths.items():
            if relation not in anchor or (-length, piece) < (
                -anchor[relation][0],
                anchor[relation][1],
            ):
                anchor[relation] = (length, piece)

    def on_line(piece: int, relation: int) -> bool:
        if relation not in anchor:
            return False
        other = anchor[relation][1]
        return bool(
            first[piece].attrs.gauges & first[other].attrs.gauges
        ) and reach.find(piece) == reach.find(other)

    neighbours: dict[int, set[int]] = defaultdict(set)
    touching: set[int] = (
        set()
    )  # pieces that join another piece, whatever its gauge or status
    switched: set[int] = (
        set()
    )  # pieces with a join of three or more of their own segments
    for group in groups if switch_groups is None else switch_groups:
        ends: dict[int, int] = defaultdict(int)
        for s in group:
            ends[pieces.find(s)] += 1
        switched.update(piece for piece, count in ends.items() if count >= 3)
    for group in groups:
        for a, b in combinations(group, 2):
            pa, pb = pieces.find(a), pieces.find(b)
            if pa == pb:
                continue
            touching.update((pa, pb))
            if segments[a].attrs.gauges & segments[b].attrs.gauges:
                neighbours[pa].add(pb)
                neighbours[pb].add(pa)
    working: set[int] = set()
    for piece, piece_members in members.items():
        if piece in suspended:
            continue
        lines = [on_line(piece, relation) for relation in relations[piece]]
        ways_here = {segments[s].way for s in piece_members}
        if (
            any(lines)
            or (not lines and ways_here & main_ways)
            or (
                not lines
                and piece not in touching
                and ways_here & own_ways
                and (ways_here & own_ways & running_ways or piece in switched)
            )
        ):
            working.add(piece)
    # Active track with no route relation of its own, whose gauge set differs from the
    # working track it joins (a 1435 mm yard off a three-rail spur, the dual-gauge sidings
    # of a yard where two gauges meet), is part of that track when working active track it
    # joins carries every one of its gauges. A dual-gauge siding off a line of one gauge
    # stays isolated, as its other gauge would make a network of its own.
    covered: dict[int, set[str]] = defaultdict(set)
    queue = deque(sorted(working))
    while queue:
        piece = queue.popleft()
        for other in sorted(neighbours[piece]):
            if other in working:
                continue
            if other in suspended:
                working.add(other)
                queue.append(other)
            elif piece not in suspended and not relations[other]:
                covered[other] |= first[piece].attrs.gauges & first[other].attrs.gauges
                if covered[other] >= first[other].attrs.gauges:
                    working.add(other)
                    queue.append(other)
    isolated: list[IsolatedPiece] = []
    for piece, piece_members in members.items():
        if piece in working:
            continue
        way_m: dict[int, float] = defaultdict(float)
        for s in piece_members:
            segment = segments[s]
            segment.attrs = replace(
                segment.attrs, flags=segment.attrs.flags | FLAG_ISOLATED
            )
            way_m[segment.way] += segment.length
        longest_way = min(way_m, key=lambda w: (-way_m[w], w))
        start = next(
            segments[s] for s in piece_members if segments[s].way == longest_way
        )
        isolated.append(
            IsolatedPiece(
                _block_name(piece_members, segments),
                sum(way_m.values()) / 1000,
                longest_way,
                start.coords[0],
            )
        )
    return sorted(isolated, key=lambda p: (-p.km, p.way))


def _split_problems(
    overrides: Overrides,
    alias: _NodeAliases,
    ways: list[_Way],
    occurrences: dict[int, list[tuple[int, int]]],
) -> list[str]:
    """force_join and force_split entries that match nothing or change nothing."""
    problems: list[str] = []
    on_track = {node for way in ways for node in way.raw.nodes}
    for a, b in overrides.joins:
        missing = [n for n in (a, b) if n not in on_track]
        if missing:
            problems.append(
                f"force_join {a} {b}: nodes {missing} are not on included track"
            )
    for node, listed in sorted(overrides.splits.items()):
        canonical = alias(node)
        if canonical not in occurrences:
            problems.append(f"force_split {node}: not on included track")
            continue
        passing = {
            ways[w].raw.id
            for w, p in occurrences[canonical]
            if 0 < p < len(ways[w].nodes) - 1
        }
        for way_id in sorted(listed - passing):
            problems.append(
                f"force_split {node}: way {way_id} in split_ways does not pass through the node"
            )
        if len(occurrences[canonical]) < 2 and not listed:
            problems.append(
                f"force_split {node}: only one way reaches the node, so there is nothing to split"
            )
    return problems


def _gauge_breaks(
    segments: list[Segment], groups: list[list[int]], group_nodes: list[int]
) -> list[GaugeBreak]:
    """The joins where two ways share no gauge and no third way at the join shares a
    gauge with both, such as a dual-gauge way where its two gauges part."""
    breaks: dict[int, set[tuple[int, tuple[str, ...]]]] = {}
    points: dict[int, tuple[float, float]] = {}
    for group, node in zip(groups, group_nodes, strict=True):
        gauges = [segments[s].attrs.gauges for s in group]
        broken = any(
            segments[group[i]].way != segments[group[j]].way
            and not gauges[i] & gauges[j]
            and not any(
                gauges[k] & gauges[i] and gauges[k] & gauges[j]
                for k in range(len(group))
            )
            for i, j in combinations(range(len(group)), 2)
        )
        if not broken:
            continue
        first = segments[group[0]]
        points.setdefault(
            node, first.coords[0] if first.start == node else first.coords[-1]
        )
        # A crossing node can hold several groups.
        breaks.setdefault(node, set()).update(
            (
                segments[s].way,
                tuple(sorted(segments[s].attrs.gauges, key=gauge_sort_key)),
            )
            for s in group
        )
    return [
        GaugeBreak(node, points[node], tuple(sorted(breaks[node])))
        for node in sorted(breaks)
    ]


def _short_network_ends(
    graph: Graph,
    segments: list[Segment],
    groups: list[list[int]],
    group_nodes: list[int],
) -> list[GaugeBreak]:
    """The nodes where the rail of a network of one gauge shorter than
    SHORT_GAUGE_NETWORK_KM ends while a way that shares another gauge with it goes on,
    such as three-rail track that meets a way tagged with only one of its gauges. Each
    way is split into segments at every node that another way shares, so a way that
    passes through a node brings two segments to it. A branch of the same gauge at the
    node counts as that gauge going on, so a cut there is found only at the other end of
    the short network."""
    gauges = [
        frozenset(k for i, k in enumerate(graph.gauges) if bits >> i & 1)
        for bits in graph.block_gauges
    ]
    neighbours: list[list[int]] = [[] for _ in gauges]
    for a, b in graph.links:
        neighbours[a].append(b)
        neighbours[b].append(a)
    network: dict[tuple[int, str], int] = {}  # (block, gauge) -> index into km
    km: list[float] = []
    for start, keys in enumerate(gauges):
        for gauge in sorted(keys - {GAUGE_UNKNOWN} - NON_STEEL):
            if (start, gauge) in network:
                continue
            network[(start, gauge)] = len(km)
            stack, total = [start], 0.0
            while stack:
                block = stack.pop()
                total += graph.block_length[block] / 1000
                for other in neighbours[block]:
                    if gauge in gauges[other] and (other, gauge) not in network:
                        network[(other, gauge)] = len(km)
                        stack.append(other)
            km.append(total)
    steel = frozenset(graph.gauges) - {GAUGE_UNKNOWN} - NON_STEEL
    ends: dict[
        int,
        tuple[
            tuple[float, float],
            set[tuple[int, tuple[str, ...]]],
            set[tuple[str, float]],
        ],
    ] = {}
    for group, node in zip(groups, group_nodes, strict=True):
        for s in group:
            keys = segments[s].attrs.gauges
            for gauge in sorted(keys):
                index = network.get((segments[s].block, gauge))
                if index is None or km[index] >= SHORT_GAUGE_NETWORK_KM:
                    continue
                # The rail of this gauge ends here (no other segment of the connection
                # has it), while a segment that shares another real gauge goes on.
                others = [segments[o].attrs.gauges for o in group if o != s]
                if any(gauge in other for other in others) or not any(
                    keys & other & steel for other in others
                ):
                    continue
                first = segments[group[0]]
                point = first.coords[0] if first.start == node else first.coords[-1]
                _, ways, short = ends.setdefault(node, (point, set(), set()))
                short.add((gauge, round(km[index], 3)))
                ways.update(
                    (
                        segments[o].way,
                        tuple(sorted(segments[o].attrs.gauges, key=gauge_sort_key)),
                    )
                    for o in group
                )
    return [
        GaugeBreak(
            node,
            point,
            tuple(sorted(ways)),
            tuple(sorted(short, key=lambda item: gauge_sort_key(item[0]))),
        )
        for node, (point, ways, short) in sorted(ends.items())
    ]


def _merge_breaks(
    disjoint: list[GaugeBreak], short_ends: list[GaugeBreak]
) -> list[GaugeBreak]:
    """Both kinds by node; a node of both kinds lists the ways of both and its short networks."""
    by_node = {b.node: b for b in disjoint}
    for end in short_ends:
        other = by_node.get(end.node)
        by_node[end.node] = (
            replace(
                other,
                ways=tuple(sorted(set(other.ways) | set(end.ways))),
                short_networks=end.short_networks,
            )
            if other
            else end
        )
    return [by_node[node] for node in sorted(by_node)]


def build_graph(raw: RawData, overrides: Overrides) -> BuildResult:
    alias = _NodeAliases(overrides.joins)
    problems: list[str] = []
    ways, unreadable, unreadable_powers = _prepare_ways(raw, overrides, alias, problems)
    # Automatic joins (docs/connectivity.md#自動で繋ぐ所): turntables first, so that
    # their ends no longer dangle, then dangling ends close to other track.
    auto_joins: list[AutoJoin] = []
    joins = list(overrides.joins)
    # Nodes where ways on different levels pass through each other are crossings
    # (docs/connectivity.md#セグメント); like crossings, they keep automatic joins away.
    first = _occurrences(ways)
    shared = {node for node, occ in first.items() if len(occ) >= 2}
    level_crossings = set(
        _grade_separated(ways, first, shared - {alias(n) for n in overrides.splits})
    )
    blocked = (
        {alias(n) for n in raw.crossings}
        | {alias(n) for n in overrides.splits}
        | level_crossings
    )
    turntable_joins = _turntable_joins(ways, raw.turntables, first, blocked, auto_joins)
    joins += turntable_joins
    alias = _realias(ways, joins)
    blocked = {alias(n) for n in raw.crossings} | {alias(n) for n in overrides.splits}
    blocked |= {alias(n) for n in level_crossings}
    joins += _snap_joins(ways, _occurrences(ways), blocked, auto_joins)
    alias = _realias(ways, joins)
    crossings = {alias(n) for n in raw.crossings}
    splits = {alias(n): listed for n, listed in overrides.splits.items()}
    occurrences = _occurrences(ways)
    problems += _split_problems(overrides, alias, ways, occurrences)
    special = {node for node, occ in occurrences.items() if len(occ) >= 2}
    # A force_split node that lists the ways to cut is a cut point of those ways even
    # when no other way reaches it.
    special |= {
        node for node, listed in splits.items() if listed and node in occurrences
    }
    grade_separated = _grade_separated(
        ways, occurrences, special - crossings - set(splits)
    )
    crossings |= set(grade_separated)
    # A force_split entry without split_ways at such a node does what the rule does
    # already: every way passes through, so each only continues straight either way.
    redundant = {
        alias(node): node
        for node, listed in overrides.splits.items()
        if not listed and alias(node) in occurrences and alias(node) not in crossings
    }
    problems += [
        f"force_split {redundant[node]}: every way passes through and they are on different levels,"
        " so the node is already a crossing"
        for node in _grade_separated(ways, occurrences, set(redundant))
    ]
    # Nodes where two ways pass through each other without railway=railway_crossing:
    # either a slip or a crossing that lacks its tag. Reported, still joined.
    untagged_shared = [
        node
        for node in sorted(special - crossings - set(splits))
        if sum(1 for w, p in occurrences[node] if 0 < p < len(ways[w].nodes) - 1) >= 2
    ]

    segments: list[Segment] = []
    seg_gauges: list[frozenset[str] | None] = []
    seg_powers: list[frozenset[str] | None] = []
    seg_linear: list[bool | None] = []
    ends_at: dict[int, list[End]] = defaultdict(list)
    through_at: dict[int, list[tuple[End, End]]] = defaultdict(list)
    for way in ways:
        last = len(way.nodes) - 1
        cuts = [0, *(i for i in range(1, last) if way.nodes[i] in special), last]
        first_segment = len(segments)
        for a, b in pairwise(cuts):
            coords = way.raw.coords[a : b + 1]
            segment = Segment(
                way=way.raw.id,
                coords=coords,
                start=way.nodes[a],
                end=way.nodes[b],
                length=line_length_m(coords),
                attrs=Attributes(
                    frozenset(), frozenset(), way.kind, way.status, way.flags
                ),
                gauge_source=way.gauge_source,
                power_source="tag",
                name=way.name,
                names=way.names,
                protection=train_protection(way.raw.tags),
            )
            index = len(segments)
            segments.append(segment)
            seg_gauges.append(way.gauges)
            seg_powers.append(way.powers)
            seg_linear.append(way.linear)
            if segment.start in special:
                ends_at[segment.start].append((index, 0))
            if segment.end in special:
                ends_at[segment.end].append((index, 1))
            if a > 0:
                through_at[way.nodes[a]].append(((index - 1, 1), (index, 0)))
        if way.nodes[0] == way.nodes[last] and way.nodes[0] in special:
            through_at[way.nodes[0]].append(
                ((len(segments) - 1, 1), (first_segment, 0))
            )

    groups: list[list[int]] = []
    group_nodes: list[int] = []  # the node of each group
    unpaired: list[tuple[int, int]] = []
    for node in sorted(ends_at):
        ends = ends_at[node]
        before = len(groups)
        if node in splits:
            # Nothing connects at a force_split node except a way passing through it
            # that the entry does not list.
            listed = splits[node]
            groups.extend(
                [a[0], b[0]]
                for a, b in through_at[node]
                if segments[a[0]].way not in listed
            )
        elif node in crossings:
            paired, single = _pair_straight(ends, through_at[node], segments)
            groups.extend(paired)
            unpaired.extend((node, segments[s].way) for s, _ in single)
        elif len(ends) > 1:
            groups.append(sorted({s for s, _ in ends}))
        group_nodes.extend([node] * (len(groups) - before))

    inferred = zip(
        segments,
        _infer_gauges(segments, seg_gauges, groups),
        _infer_powers(seg_powers, groups),
        _infer_linear(seg_linear, groups),
        strict=True,
    )
    for segment, (gauges, gauge_source), (powers, power_source), linear in inferred:
        flags = segment.attrs.flags | (FLAG_LINEAR_MOTOR if linear else 0)
        segment.attrs = replace(
            segment.attrs, gauges=gauges, powers=powers, flags=flags
        )
        segment.gauge_source = gauge_source
        segment.power_source = power_source
    folded = _fold_gauges(segments)
    folded_powers = _fold_powers(segments)
    # Track that meets only on a turntable or traverser has no switch there.
    turntable_nodes = {alias(node) for pair in turntable_joins for node in pair}
    switch_groups = [
        g
        for g, node in zip(groups, group_nodes, strict=True)
        if node not in turntable_nodes
    ]
    isolated = _flag_isolated(
        ways, segments, groups, raw.route_relations, switch_groups
    )

    gauge_keys = sorted(
        {g for s in segments for g in s.attrs.gauges}, key=gauge_sort_key
    )
    gauge_bit = {g: 1 << i for i, g in enumerate(gauge_keys)}
    power_keys = sorted(
        {p for s in segments for p in s.attrs.powers}, key=power_sort_key
    )
    power_bit = {p: 1 << i for i, p in enumerate(power_keys)}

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
    joints: dict[tuple[int, int], set[tuple[float, float]]] = defaultdict(set)
    for group, node in zip(groups, group_nodes, strict=True):
        touching = sorted({segments[s].block for s in group})
        links.update(combinations(touching, 2))
        if len({_vehicle_attrs(segments[s].attrs) for s in group}) > 1:
            first = segments[group[0]]
            point = first.coords[0] if first.start == node else first.coords[-1]
            for a, b in combinations(touching, 2):
                joints[(a, b)].add(point)

    block_names = [_block_name(m, segments) for m in members]
    names = sorted({n for n in block_names if n is not None})
    name_index = {n: i for i, n in enumerate(names)}
    graph = Graph(gauges=gauge_keys, powers=power_keys, kinds=list(KINDS), names=names)
    for block, member_list in enumerate(members):
        attrs = segments[member_list[0]].attrs
        graph.block_gauges.append(sum(gauge_bit[g] for g in attrs.gauges))
        graph.block_power.append(sum(power_bit[p] for p in attrs.powers))
        name = block_names[block]
        graph.block_name.append(NO_NAME if name is None else name_index[name])
        # Stored as f32 in graph.bin; keep the same value in memory so the report and
        # the validation see what the web app sees.
        length = sum(segments[s].length for s in member_list)
        graph.block_length.append(struct.unpack("<f", struct.pack("<f", length))[0])
        lons = [lon for s in member_list for lon, _ in segments[s].coords]
        lats = [lat for s in member_list for _, lat in segments[s].coords]
        graph.block_bbox.append(
            struct.unpack(
                "<4f", struct.pack("<4f", min(lons), min(lats), max(lons), max(lats))
            )
        )
        graph.block_kind.append(KINDS.index(attrs.kind))
        graph.block_status.append(attrs.status)
        graph.block_flags.append(attrs.flags)
    graph.links = sorted(links)
    link_index = {link: i for i, link in enumerate(graph.links)}
    boundaries = sorted(
        Boundary(link_index[(a, b)], lon, lat)
        for (a, b), points in joints.items()
        if _vehicle_attrs(segments[members[a][0]].attrs)
        != _vehicle_attrs(segments[members[b][0]].attrs)
        for lon, lat in points
    )

    way_km: dict[int, float] = defaultdict(float)
    for segment in segments:
        way_km[segment.way] += segment.length / 1000
    odd = [
        OddGauge(w, value, way_km[w], "unreadable")
        for w, value in sorted(unreadable.items())
    ]
    folded_ways: dict[tuple[int, str], float] = defaultdict(float)
    for way in ways:
        for g in sorted((way.gauges or frozenset()) & folded.keys()):
            folded_ways[(way.raw.id, g)] += way_km[way.raw.id]
    odd += [OddGauge(w, g, km, "folded") for (w, g), km in sorted(folded_ways.items())]
    odd_powers = [
        OddPower(w, value, way_km[w], "unreadable")
        for w, value in sorted(unreadable_powers.items())
    ]
    folded_power_ways: dict[tuple[int, str], float] = defaultdict(float)
    for way in ways:
        for p in sorted((way.powers or frozenset()) & folded_powers.keys()):
            folded_power_ways[(way.raw.id, p)] += way_km[way.raw.id]
    odd_powers += [
        OddPower(w, p, km, "folded") for (w, p), km in sorted(folded_power_ways.items())
    ]

    return BuildResult(
        graph=graph,
        segments=segments,
        stations=raw.stations,
        osm_timestamp=raw.osm_timestamp,
        near_misses=_near_misses(ways, occurrences),
        auto_joins=sorted(
            auto_joins, key=lambda j: (j.reason, j.distance, j.node, j.way)
        ),
        isolated=isolated,
        abolished=_abolished(raw, overrides),
        untagged_shared_nodes=untagged_shared,
        grade_separated_nodes=grade_separated,
        unpaired_crossing_ends=sorted(set(unpaired)),
        odd_gauges=odd,
        odd_powers=odd_powers,
        boundaries=boundaries,
        gauge_breaks=_merge_breaks(
            _gauge_breaks(segments, groups, group_nodes),
            _short_network_ends(graph, segments, groups, group_nodes),
        ),
        override_problems=problems,
        missing_locations=raw.missing_locations,
    )
